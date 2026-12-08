from solution import Scheduler


def drain(s, outcomes):
    """Run jobs in order, applying outcomes[job_id] (default True)."""
    seen = []
    while True:
        job = s.next_ready()
        if job is None:
            return seen
        seen.append(job)
        s.complete(job, outcomes.get(job, True))


# --- #1 dependencies must be SUCCEEDED ------------------------------------


def test_dependent_not_ready_while_dep_running():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    assert s.next_ready() == "a"
    assert s.next_ready() is None


def test_dependent_ready_after_dep_succeeds():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.complete(s.next_ready(), True)
    assert s.next_ready() == "b"


def test_multiple_deps_all_required():
    s = Scheduler()
    s.submit("a")
    s.submit("b")
    s.submit("c", deps=("a", "b"))
    s.complete(s.next_ready(), True)
    nxt = s.next_ready()
    assert nxt == "b"
    s.complete(nxt, True)
    assert s.next_ready() == "c"


# --- #4 FIFO tie-break ----------------------------------------------------


def test_equal_priority_is_fifo_not_alphabetical():
    s = Scheduler()
    s.submit("z")
    s.submit("a")
    assert s.next_ready() == "z"


def test_priority_beats_submission_order():
    s = Scheduler()
    s.submit("low", priority=0)
    s.submit("high", priority=5)
    assert s.next_ready() == "high"


def test_three_way_ordering():
    s = Scheduler()
    s.submit("c", priority=1)
    s.submit("b", priority=2)
    s.submit("a", priority=1)
    order = []
    for _ in range(3):
        job = s.next_ready()
        order.append(job)
        s.complete(job, True)
    assert order == ["b", "c", "a"]


# --- #3 retry keeps original position -------------------------------------


def test_retry_keeps_original_fifo_position():
    s = Scheduler()
    s.submit("first", max_retries=1)
    s.submit("second")
    assert s.next_ready() == "first"
    s.complete("first", False)
    assert s.next_ready() == "first"


def test_retry_does_not_starve_same_priority_peer():
    s = Scheduler()
    s.submit("a", max_retries=2)
    s.submit("b")
    s.complete(s.next_ready(), False)
    assert s.next_ready() == "a"
    s.complete("a", False)
    assert s.next_ready() == "a"
    s.complete("a", False)
    assert s.next_ready() == "b"


def test_retries_exhausted_marks_failed():
    s = Scheduler()
    s.submit("a", max_retries=1)
    s.complete(s.next_ready(), False)
    s.complete(s.next_ready(), False)
    assert s.state("a") == "FAILED"


def test_no_retries_fails_immediately():
    s = Scheduler()
    s.submit("a")
    s.complete(s.next_ready(), False)
    assert s.state("a") == "FAILED"


# --- #5 failure blocks dependents -----------------------------------------


def test_failed_job_blocks_direct_dependent():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.complete(s.next_ready(), False)
    assert s.state("a") == "FAILED"
    assert s.state("b") == "BLOCKED"


def test_failure_blocks_transitively():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.submit("c", deps=("b",))
    s.complete(s.next_ready(), False)
    assert s.state("c") == "BLOCKED"


def test_blocked_job_never_becomes_ready():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.complete(s.next_ready(), False)
    assert s.next_ready() is None


def test_failure_does_not_touch_succeeded_jobs():
    s = Scheduler()
    s.submit("a")
    s.submit("b")
    s.submit("c", deps=("a", "b"))
    s.complete(s.next_ready(), True)
    s.complete(s.next_ready(), False)
    assert s.state("a") == "SUCCEEDED"
    assert s.state("c") == "BLOCKED"


# --- #2 cancel cascades ---------------------------------------------------


def test_cancel_cascades_to_dependents():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.cancel("a")
    assert s.state("b") == "CANCELLED"


def test_cancel_cascades_transitively():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.submit("c", deps=("b",))
    s.cancel("a")
    assert s.state("c") == "CANCELLED"


def test_cancel_does_not_touch_succeeded_dependents():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.complete(s.next_ready(), True)
    s.complete(s.next_ready(), True)
    s.cancel("a")
    assert s.state("b") == "SUCCEEDED"


def test_cancel_on_terminal_job_is_noop():
    s = Scheduler()
    s.submit("a")
    s.complete(s.next_ready(), True)
    s.cancel("a")
    assert s.state("a") == "SUCCEEDED"


def test_cancelled_job_is_not_ready():
    s = Scheduler()
    s.submit("a")
    s.cancel("a")
    assert s.next_ready() is None


# --- interactions ---------------------------------------------------------


def test_cancel_and_failure_use_distinct_states():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.submit("x")
    s.submit("y", deps=("x",))
    s.complete(s.next_ready(), False)  # a fails -> b BLOCKED
    s.cancel("x")  # x cancelled -> y CANCELLED
    assert s.state("b") == "BLOCKED"
    assert s.state("y") == "CANCELLED"


def test_blocked_dependent_is_not_overwritten_by_later_cancel():
    s = Scheduler()
    s.submit("a")
    s.submit("b", deps=("a",))
    s.complete(s.next_ready(), False)
    s.cancel("a")
    assert s.state("a") == "FAILED"
    assert s.state("b") == "BLOCKED"


def test_retry_then_failure_blocks_dependents():
    s = Scheduler()
    s.submit("a", max_retries=1)
    s.submit("b", deps=("a",))
    s.complete(s.next_ready(), False)
    assert s.state("a") == "PENDING"
    assert s.state("b") == "PENDING"
    s.complete(s.next_ready(), False)
    assert s.state("b") == "BLOCKED"


def test_retry_preserves_order_against_higher_priority_arrival():
    s = Scheduler()
    s.submit("a", max_retries=1)
    s.submit("b", priority=3)
    assert s.next_ready() == "b"
    s.complete("b", True)
    assert s.next_ready() == "a"
    s.complete("a", False)
    assert s.next_ready() == "a"


def test_diamond_dependency_blocks_once():
    s = Scheduler()
    s.submit("root")
    s.submit("left", deps=("root",))
    s.submit("right", deps=("root",))
    s.submit("join", deps=("left", "right"))
    s.complete(s.next_ready(), False)
    assert s.state("left") == "BLOCKED"
    assert s.state("right") == "BLOCKED"
    assert s.state("join") == "BLOCKED"


# --- #6 stats -------------------------------------------------------------


def test_submitted_counts_jobs_not_retries():
    s = Scheduler()
    s.submit("a", max_retries=2)
    s.submit("b")
    s.complete(s.next_ready(), False)
    s.complete(s.next_ready(), False)
    assert s.stats()["submitted"] == 2


def test_attempts_counts_starts():
    s = Scheduler()
    s.submit("a", max_retries=1)
    s.complete(s.next_ready(), False)
    s.complete(s.next_ready(), True)
    assert s.stats()["attempts"] == 2


def test_stats_state_counts():
    s = Scheduler()
    s.submit("ok")
    s.submit("bad")
    s.submit("downstream", deps=("bad",))
    s.submit("gone")
    s.complete(s.next_ready(), True)
    s.complete(s.next_ready(), False)
    s.cancel("gone")
    st = s.stats()
    assert st["submitted"] == 4
    assert st["succeeded"] == 1
    assert st["failed"] == 1
    assert st["blocked"] == 1
    assert st["cancelled"] == 1


def test_full_run_is_consistent():
    s = Scheduler()
    s.submit("build", priority=2)
    s.submit("test", deps=("build",), max_retries=1)
    s.submit("deploy", deps=("test",))
    s.submit("docs")
    seen = drain(s, {"test": False})
    assert seen[0] == "build"
    assert seen.count("test") == 2
    assert s.state("deploy") == "BLOCKED"
    assert s.state("docs") == "SUCCEEDED"
    assert s.stats()["submitted"] == 4
