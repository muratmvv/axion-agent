import heapq
import threading
class PriorityTaskQueue:
    def __init__(self):
        self.tasks = []
        self.lock = threading.Lock()
        self.leases = {}

    def enqueue(self, task_id: str, payload: dict, priority: int = 10, max_retries: int = 2):
        with self.lock:
            heapq.heappush(self.tasks, (priority, task_id, payload, max_retries))

    def lease_next(self, worker_id: str, lease_seconds: float = 5.0) -> dict | None:
        with self.lock:
            if not self.tasks:
                return None
            priority, task_id, payload, retries = heapq.heappop(self.tasks)
            self.leases[task_id] = (worker_id, time.time() + lease_seconds)
            return {'task_id': task_id, 'payload': payload, 'retries_left': retries}

    def ack(self, task_id: str):
        with self.lock:
            if task_id in self.leases:
                del self.leases[task_id]

    def nack(self, task_id: str, retry_delay: float = 0.0):
        with self.lock:
            if task_id in self.leases:
                del self.leases[task_id]
            else:
                priority, _, payload, retries = heapq.heappop(self.tasks)
                if retries > 0:
                    heapq.heappush(self.tasks, (priority + 1, task_id, payload, retries - 1))
                    time.sleep(retry_delay)
                else:
                    self.dead_letters.append((task_id, payload, 'max_retries_exceeded'))

    def requeue_expired_leases(self):
        with self.lock:
            current_time = time.time()
            for task_id, (worker_id, lease_expiry) in list(self.leases.items()):
                if lease_expiry < current_time:
                    del self.leases[task_id]
                    heapq.heappush(self.tasks, (10, task_id, {'payload': 'requeued'}, 2))