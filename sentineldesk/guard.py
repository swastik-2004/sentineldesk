class Guard:
    def __init__(self, per_ip_limit: int, window_seconds: float, daily_cap: int) -> None:
        self.per_ip_limit = per_ip_limit
        self.window_seconds = window_seconds
        self.daily_cap = daily_cap
        self.ip_tickets: dict[str, list[float]] = {}
        self.daily_tickets: list[float] = []

    def check(self, ip: str, now: float) -> tuple[bool, str]:
        """(True, "ok") if this ticket may run, else (False, reason shown to the user)."""
        # Read without storing, then prune expired timestamps
        ip_tickets = [
            t for t in self.ip_tickets.get(ip, [])
            if now - t < self.window_seconds
        ]
        if not ip_tickets:
            self.ip_tickets.pop(ip, None)

        # Check per-IP limit
        if len(ip_tickets) >= self.per_ip_limit:
            self.ip_tickets[ip] = ip_tickets
            return False, f"Too many requests from your IP ({len(ip_tickets)} in the last {self.window_seconds:.0f} seconds)."

        # Check daily cap
        self.daily_tickets[:] = [t for t in self.daily_tickets if now - t < 86400]
        if len(self.daily_tickets) >= self.daily_cap:
            if ip_tickets:
                self.ip_tickets[ip] = ip_tickets
            return False, f"Too many requests today ({len(self.daily_tickets)} in the last 24 hours)."

        # Record this ticket only when allowed
        ip_tickets.append(now)
        self.ip_tickets[ip] = ip_tickets
        self.daily_tickets.append(now)
        return True, "ok"


if __name__ == "__main__":
    g = Guard(per_ip_limit=3, window_seconds=60, daily_cap=5)
    t = 1_000_000.0

    # 1. Per-IP limit reached
    assert all(g.check("1.1.1.1", t + i)[0] for i in range(3))
    assert not g.check("1.1.1.1", t + 3)[0]

    # 2. Other IP still allowed
    assert g.check("2.2.2.2", t + 4)[0]

    # 3. Window passes -> first IP allowed again (hits daily cap of 5)
    assert g.check("1.1.1.1", t + 65)[0]

    # 4. Daily cap reached
    assert not g.check("3.3.3.3", t + 66)[0]

    # 5. Memory bug check: 1,000 new IPs after daily cap -> no new IPs stored
    for i in range(1000):
        assert not g.check(f"10.0.{i // 256}.{i % 256}", t + 67)[0]
    assert len(g.ip_tickets) <= 2

    # 6. 24 hours later -> daily cap resets
    assert g.check("3.3.3.3", t + 86400 + 70)[0]

    print("all guard checks passed")