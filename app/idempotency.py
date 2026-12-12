class Idempotency:
    """
    Two layers of dedupe, both atomic (SET NX with TTL):
      1. delivery id  -> GitHub retrying the exact same webhook delivery
      2. issue key    -> the same issue labeled twice (re-label, two people at once)
         IN_PROGRESS is a short lease so a crash does not block retries forever;
         DONE is kept longer. A failed run releases the key so re-labeling retries it.
    Redis is a fast guard, not the source of truth: the processor also checks GitHub
    for an existing branch before creating anything.
    """

    DELIVERY_TTL_S = 24 * 3600
    LEASE_TTL_S = 600
    DONE_TTL_S = 7 * 24 * 3600

    def __init__(self, redis_client):
        self.r = redis_client

    @staticmethod
    def _issue_key(owner: str, repo: str, number: int) -> str:
        return f"issue:{owner}/{repo}#{number}"

    def first_delivery(self, delivery_id: str) -> bool:
        return bool(self.r.set(f"delivery:{delivery_id}", "1", nx=True, ex=self.DELIVERY_TTL_S))

    def claim_issue(self, owner: str, repo: str, number: int) -> bool:
        return bool(self.r.set(self._issue_key(owner, repo, number), "IN_PROGRESS",
                               nx=True, ex=self.LEASE_TTL_S))

    def mark_done(self, owner: str, repo: str, number: int) -> None:
        self.r.set(self._issue_key(owner, repo, number), "DONE", ex=self.DONE_TTL_S)

    def release(self, owner: str, repo: str, number: int) -> None:
        self.r.delete(self._issue_key(owner, repo, number))
