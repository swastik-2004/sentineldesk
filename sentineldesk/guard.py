"""Demo guard: per-IP and daily limits checked before any model call. Swastik writes this.

Tests: tests/test_guard.py (run all with: pytest)
"""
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
