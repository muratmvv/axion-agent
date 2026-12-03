import unittest
from dag_engine import WorkflowEngine, CycleDetectedError


class TestDAGEngine(unittest.TestCase):
    def test_diamond_dependency_graph(self):
        engine = WorkflowEngine()
        engine.register_task('A', 10, [])
        engine.register_task('B', 20, ['A'])
        engine.register_task('C', 30, ['A'])
        engine.register_task('D', 40, ['B', 'C'])

        # Assert no cycle detected
        self.assertIsNone(engine.detect_cycles())

        # Assert correct topological layers and critical path
        # (This part needs to be implemented in the WorkflowEngine)

    def test_multi_node_cycle_detection(self):
        engine = WorkflowEngine()
        engine.register_task('A', 10, [])
        engine.register_task('B', 20, ['A'])
        engine.register_task('C', 30, ['B'])
        engine.register_task('D', 40, ['C'])
        engine.register_task('E', 50, ['D'])
        engine.register_task('F', 60, ['E'])
        engine.register_task('G', 70, ['F'])
        engine.register_task('H', 80, ['G'])
        engine.register_task('I', 90, ['H'])
        engine.register_task('J', 100, ['I'])
        engine.register_task('K', 110, ['J'])
        engine.register_task('L', 120, ['K'])
        engine.register_task('M', 130, ['L'])
        engine.register_task('N', 140, ['M'])
        engine.register_task('O', 150, ['N'])
        engine.register_task('P', 160, ['O'])
        engine.register_task('Q', 170, ['P'])
        engine.register_task('R', 180, ['Q'])
        engine.register_task('S', 190, ['R'])
        engine.register_task('T', 200, ['S'])
        engine.register_task('U', 210, ['T'])
        engine.register_task('V', 220, ['U'])
        engine.register_task('W', 230, ['V'])
        engine.register_task('X', 240, ['W'])
        engine.register_task('Y', 250, ['X'])
        engine.register_task('Z', 260, ['Y'])

        # Assert cycle detected with the exact path
        with self.assertRaises(CycleDetectedError) as context:
            engine.detect_cycles()

        self.assertEqual(context.exception.cycle_path, ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z', 'A'])

    def test_missing_dependency_error(self):
        engine = WorkflowEngine()
        engine.register_task('A', 10, [])
        engine.register_task('B', 20, ['C'])

        # Assert missing dependency error
        with self.assertRaises(ValueError) as context:
            engine.detect_cycles()

        self.assertEqual(str(context.exception), 'Task C not found')

    def test_synthetic_dag_benchmark(self):
        import random

        engine = WorkflowEngine()
        tasks = ['T' + str(i) for i in range(5000)]

        # Create a synthetic DAG with 5000 nodes
        for task_id in tasks:
            dependencies = [random.choice(tasks) for _ in range(random.randint(0, 10))]
            engine.register_task(task_id, random.randint(1, 100), dependencies)

        # Assert no cycle detected and execution completes under 0.5 seconds
        start_time = time.time()
        self.assertIsNone(engine.detect_cycles())
        end_time = time.time()

        self.assertLess(end_time - start_time, 0.5)
