"""Runs one solution on the hidden inputs, alone in a `python -I -S` process.

Reads {"source", "entry", "observe", "inputs"} as JSON on stdin and writes one
JSON line: {"outputs": [...]} or {"error": "..."}. Every output is reduced here
to plain builtin values, checked by exact type, before the harness sees it, so
nothing the solution defines (an __eq__ that always says yes, a lying __repr__)
takes part in the comparison. The comparison happens in the harness process,
which never runs solution code. Stdlib only: no site-packages on the path. The
solution is shut in first (see _inside.py), so it can't read the reference.
"""

import json
import os
import sys
import threading
import time

if __package__:  # run alone, it finds _inside.py's text in front of its own
    from ._inside import close_in

FILENAME = "solution.py"

# Bound before the solution runs, so patching builtins or modules can't reach them.
_type, _repr, _dumps, _write, _sleep = type, repr, json.dumps, os.write, time.sleep
_SLEEPS: list = []
_EXCEPTIONS = {"ValueError": ValueError, "TypeError": TypeError, "UnicodeError": UnicodeError}


def plain(v):
    t = _type(v)
    if v is None or t is bool or t is int or t is str:
        return v
    if t is float:
        return {"float": _repr(v)}
    if t is list:
        return [plain(x) for x in v]
    if t is tuple:
        return {"tuple": [plain(x) for x in v]}
    if t is dict:
        return {"dict": [[plain(k), plain(x)] for k, x in v.items()]}
    return {"opaque": t.__qualname__}  # subclasses included: never equal to a plain value


def unplain(v):
    if isinstance(v, list):
        return [unplain(x) for x in v]
    if isinstance(v, dict):
        ((tag, x),) = v.items()
        if tag == "tuple":
            return tuple(unplain(i) for i in x)
        if tag == "dict":
            return {unplain(k): unplain(i) for k, i in x}
        if tag == "float":
            return float(x)
    return v


# Observers: how to exercise a solution on one input. They return raw values only;
# judging them is the harness's job.


def call(fn, args):
    return fn(*args)


def lru(cls, args):
    capacity, ops = args
    cache, gets = cls(capacity), []
    for op in ops:
        if op[0] == "put":
            cache.put(op[1], op[2])
        else:
            gets.append(cache.get(op[1]))
    return gets


def retry(make, args):
    kwargs, failures, raised = args
    if "exceptions" in kwargs:
        kwargs = {**kwargs, "exceptions": tuple(_EXCEPTIONS[n] for n in kwargs["exceptions"])}
    calls = [0]

    def target():
        calls[0] += 1
        if calls[0] <= failures:
            raise _EXCEPTIONS[raised](f"attempt {calls[0]}")
        return "ok"

    target.__name__ = target.__qualname__ = f"fails_{failures}_times"
    target.__doc__ = f"Raises {raised} on the first {failures} calls."
    _SLEEPS.clear()
    wrapped = make(**kwargs)(target)
    try:
        result = ["returned", wrapped()]
    except Exception as exc:
        result = ["raised", _type(exc).__name__, str(exc)]
    return [result, list(_SLEEPS), calls[0], wrapped.__name__, wrapped.__doc__]


def counter(cls, args):
    threads, per_thread = args
    c = cls()

    def trace(frame, event, arg):
        if frame.f_code.co_filename != FILENAME:
            return None
        frame.f_trace_opcodes = True

        def step(frame, event, arg):
            _sleep(0)  # offer the GIL to another thread between every opcode of the solution
            return step

        return step

    def work():
        for _ in range(per_thread):
            c.increment()

    workers = [threading.Thread(target=work) for _ in range(threads)]
    threading.settrace(trace)
    try:
        for w in workers:
            w.start()
        for w in workers:
            w.join()
    finally:
        threading.settrace(None)
    return c.value


def csv_file(fn, args):
    import csv

    (rows,) = args
    with open("data.csv", "w", newline="") as f:
        csv.writer(f).writerows(rows)
    return fn(os.path.abspath("data.csv"))


OBSERVERS = {"call": call, "lru": lru, "retry": retry, "counter": counter, "csv": csv_file}


def main() -> None:
    spec = json.loads(sys.stdin.read())
    out = os.dup(1)
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)  # the solution's prints go nowhere; results go to `out`
    os.dup2(quiet, 2)

    def emit(obj):
        _write(out, (_dumps(obj) + "\n").encode())

    if spec["observe"] == "retry":
        time.sleep = _SLEEPS.append  # before the solution imports anything from time
    # A real module, because dataclasses and typing look a class's module up by name.
    module = sys.modules["solution"] = _type(sys)("solution")
    namespace = module.__dict__
    close_in("a solution can read only Python's library and its own folder", writes=True)
    try:
        exec(compile(spec["source"], FILENAME, "exec"), namespace)
        target = namespace[spec["entry"]]
    except BaseException as exc:
        emit({"error": f"{_type(exc).__name__}: {exc}"[:300]})
        return
    observe = OBSERVERS[spec["observe"]]
    outputs = []
    for args in unplain(spec["inputs"]):
        try:
            outputs.append(plain(observe(target, args)))
        except BaseException as exc:
            outputs.append({"raises": _type(exc).__name__})
    emit({"outputs": outputs})


if __name__ == "__main__":
    main()
