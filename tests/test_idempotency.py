from app.idempotency import Idempotency


class FakeRedis:
    """Minimal stand-in for redis-py's set(nx=, ex=) and delete."""

    def __init__(self):
        self.store = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.store:
            return None
        self.store[key] = value
        return True

    def delete(self, key):
        self.store.pop(key, None)


def test_same_delivery_only_first_wins():
    idem = Idempotency(FakeRedis())
    assert idem.first_delivery("d1") is True
    assert idem.first_delivery("d1") is False


def test_relabel_with_new_delivery_id_is_still_deduped_by_issue():
    idem = Idempotency(FakeRedis())
    assert idem.claim_issue("o", "r", 7) is True
    assert idem.claim_issue("o", "r", 7) is False  # second label event, new delivery id


def test_release_allows_retry_after_failure():
    idem = Idempotency(FakeRedis())
    assert idem.claim_issue("o", "r", 7)
    idem.release("o", "r", 7)
    assert idem.claim_issue("o", "r", 7) is True


def test_done_blocks_reprocessing():
    idem = Idempotency(FakeRedis())
    idem.claim_issue("o", "r", 7)
    idem.mark_done("o", "r", 7)
    assert idem.claim_issue("o", "r", 7) is False
