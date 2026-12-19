"""The demo guard (sentineldesk/guard.py). Each test builds its own Guard, so tests don't depend on each other."""
from sentineldesk.guard import Guard

T = 1_000_000.0  # a fixed "now"; time is passed in, so tests never sleep


def make_guard(per_ip_limit=3, window_seconds=60, daily_cap=5):
    return Guard(per_ip_limit=per_ip_limit, window_seconds=window_seconds, daily_cap=daily_cap)


def test_per_ip_limit_blocks_the_fourth_ticket():
    g = make_guard()
    assert all(g.check("1.1.1.1", T + i)[0] for i in range(3))
    allowed, reason = g.check("1.1.1.1", T + 3)
    assert not allowed
    assert "your IP" in reason


def test_another_ip_is_not_affected():
    g = make_guard()
    for i in range(3):
        g.check("1.1.1.1", T + i)
    assert g.check("2.2.2.2", T + 4)[0]


def test_window_slides_and_the_ip_is_allowed_again():
    g = make_guard()
    for i in range(3):
        g.check("1.1.1.1", T + i)
    assert not g.check("1.1.1.1", T + 30)[0]
    assert g.check("1.1.1.1", T + 65)[0]  # the first three are now more than 60 s old


def test_a_rejected_ticket_does_not_count():
    g = make_guard(per_ip_limit=1)
    assert g.check("1.1.1.1", T)[0]
    assert not g.check("1.1.1.1", T + 30)[0]  # rejected: must not be recorded
    assert g.check("1.1.1.1", T + 61)[0]      # if T + 30 had counted, this would still be blocked


def test_daily_cap_counts_all_ips_together():
    g = make_guard(daily_cap=5)
    for i in range(5):
        assert g.check(f"10.0.0.{i}", T + i)[0]
    allowed, reason = g.check("10.0.0.99", T + 10)
    assert not allowed
    assert "today" in reason


def test_daily_cap_is_a_rolling_24_hours():
    g = make_guard(daily_cap=5)
    for i in range(5):
        g.check(f"10.0.0.{i}", T + i)
    assert not g.check("10.0.0.99", T + 86_000)[0]       # still inside 24 h of the first ticket
    assert g.check("10.0.0.99", T + 86_400 + 10)[0]      # all five are now older than 24 h


def test_rejected_new_ips_are_not_stored():
    """The memory bug: once the cap is hit, every new IP used to leave an entry behind."""
    g = make_guard(daily_cap=2)
    g.check("1.1.1.1", T)
    g.check("2.2.2.2", T + 1)
    for i in range(1000):
        assert not g.check(f"10.0.{i // 256}.{i % 256}", T + 2)[0]
    assert len(g.ip_tickets) <= 2
