# DAG Engine for Task Scheduling and Critical Path Analysis

class CycleDetectedError(Exception):
    def __init__(self, cycle_path):
        self.cycle_path = cycle_path
        super().__init__(f"Cycle detected: {cycle_path}")


class WorkflowEngine:
    def __init__(self):
        self.tasks = {}
        self.graph = {}
        self.colors = {}

    def register_task(self, task_id, duration_ms, dependencies):
        if task_id in self.tasks:
            raise ValueError(f"Task {task_id} already registered")

        self.tasks[task_id] = {'duration_ms': duration_ms, 'dependencies': dependencies}
        self.graph[task_id] = set(dependencies)
        self.colors[task_id] = 'UNVISITED'

    def detect_cycles(self):
        for task in self.tasks:
            if self.colors[task] == 'UNVISITED':
                try:
                    self._dfs(task, [])
                except CycleDetectedError as e:
                    return e.cycle_path

        return None

    def _dfs(self, current_task, path):
        path.append(current_task)
        self.colors[current_task] = 'VISITING'

        for neighbor in self.graph[current_task]:
            if self.colors[neighbor] == 'UNVISITED':
                self._dfs(neighbor, path)
            elif self.colors[neighbor] == 'VISITING':
                raise CycleDetectedError(path[path.index(neighbor):] + [current_task])

        path.pop()
        self.colors[current_task] = 'VISITED'

    def compute_critical_path(self):
        # Implement topological sorting, earliest/latest times, and slack calculation
        pass
