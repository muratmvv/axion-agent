import unittest
from task_queue import PriorityTaskQueue
class TestPriorityTaskQueue(unittest.TestCase):
    def test_priority_ordering(self):
        queue = PriorityTaskQueue()
        queue.enqueue('task1', {'priority': 1})
        queue.enqueue('task2', {'priority': 2})
        self.assertEqual(queue.lease_next('worker1')['task_id'], 'task1')

    def test_retry_exhaustion(self):
        queue = PriorityTaskQueue()
        queue.enqueue('task1', {'priority': 1}, max_retries=1)
        queue.nack('task1')
        self.assertEqual(queue.lease_next('worker1')['task_id'], 'task1')
        queue.nack('task1')
        self.assertIsNone(queue.lease_next('worker2'))

    def test_expired_lease_recovery(self):
        queue = PriorityTaskQueue()
        queue.enqueue('task1', {'priority': 1})
        lease = queue.lease_next('worker1', lease_seconds=0.1)
        time.sleep(0.2)
        self.assertIsNone(queue.lease_next('worker2'))
        queue.requeue_expired_leases()
        self.assertEqual(queue.lease_next('worker3')['task_id'], 'task1')

    def test_throughput(self):
        import time
        queue = PriorityTaskQueue()
        start_time = time.time()
        for i in range(10000):
            queue.enqueue(f'task{i}', {'priority': 1})
        for i in range(10000):
            queue.lease_next(f'worker{i}')
        for i in range(10000):
            queue.ack(f'task{i}')
        elapsed_time = time.time() - start_time
        self.assertLess(elapsed_time, 0.25)

    def test_retry_metrics(self):
        queue = PriorityTaskQueue()
        queue.enqueue('task1', {'priority': 1}, max_retries=3)
        queue.nack('task1')
        queue.nack('task1')
        queue.nack('task1')
        self.assertEqual(queue.dead_letters[0][2], 'max_retries_exceeded')