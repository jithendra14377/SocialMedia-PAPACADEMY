"""Stop and time limit for a post that is being made.

  stop(job_id)     the user pressed Cancel: every wait below ends at once with Cancelled
  pause(seconds)   used instead of time.sleep while waiting for a service
  left()           seconds that are still allowed for the present piece of work
  limit(minutes)   a shorter time limit for one piece of work, for example one video service

GENERATION_MINUTES (default 15) in .env is the longest time for pictures and video of one post.
Outside of a post (a script, a test) nothing is limited and nothing can be stopped.
"""
import contextvars
import os
import threading
import time
from contextlib import contextmanager


class Cancelled(BaseException):
    """Not an Exception on purpose: "try the next service" must never catch it."""


_STOP: contextvars.ContextVar = contextvars.ContextVar("run_stop", default=None)      # the Event of the post
_END: contextvars.ContextVar = contextvars.ContextVar("run_end", default=None)        # time.monotonic() when the time is over
_running: dict[int, threading.Event] = {}


def minutes() -> float:
    try:
        return max(2.0, min(120.0, float(os.environ.get("GENERATION_MINUTES", "").strip() or 15)))
    except ValueError:
        return 15.0


def start(job_id: int, work, *args) -> threading.Thread:
    """Runs work(*args) for this post in its own thread, which can be stopped."""
    event = _running[job_id] = threading.Event()

    def go():
        _STOP.set(event)
        _END.set(time.monotonic() + minutes() * 60)
        try:
            work(*args)
        except Cancelled:
            print(f"[agent] job {job_id} was stopped")
        finally:
            if _running.get(job_id) is event:
                _running.pop(job_id, None)

    t = threading.Thread(target=contextvars.Context().run, args=(go,), daemon=True, name=f"post-{job_id}")
    t.start()
    return t


def stop(job_id: int) -> None:
    event = _running.get(job_id)
    if event:
        event.set()


def check() -> None:
    event = _STOP.get()
    if event and event.is_set():
        raise Cancelled()


def left() -> float:
    return max(0.0, _END.get() - time.monotonic()) if _END.get() else 1e9


def pause(seconds: float) -> None:
    check()
    event, seconds = _STOP.get(), min(seconds, left())
    if event:
        event.wait(seconds)
        check()
    else:
        time.sleep(seconds)


@contextmanager
def limit(most: float):
    """At most `most` minutes for the work inside, and never longer than the whole post may take."""
    end = time.monotonic() + most * 60
    token = _END.set(min(end, _END.get()) if _END.get() else end)
    try:
        yield
    finally:
        _END.reset(token)


@contextmanager
def turn(gate: threading.Semaphore):
    """Waits for a free place, but can be stopped while it waits. Gives up (False) when the time is over."""
    got = False
    while not got and left() > 0:
        check()
        got = gate.acquire(timeout=0.5)
    try:
        yield got
    finally:
        if got:
            gate.release()


def carry(work):
    """For thread pools: the helper threads can be stopped together with the post."""
    here = contextvars.copy_context()
    return lambda *args: here.copy().run(work, *args)
