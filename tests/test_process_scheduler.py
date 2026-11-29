import unittest
from contextlib import redirect_stdout
from io import StringIO

from filesystem.disk_io import IOFileSystem
from filesystem.memory import Memory, PAGE_SIZE
from filesystem.memory_cli import MemoryCommands


def simulator():
    fs = IOFileSystem(16, 4096, swap_blocks=16)
    return Memory(fs, 6 * PAGE_SIZE, 4 * PAGE_SIZE, PAGE_SIZE, 16, "lru")


class ProcessSchedulerTests(unittest.TestCase):
    def test_priority_round_robin_references_and_context_metrics(self):
        memory = simulator()
        memory.create("a", PAGE_SIZE, "normal", "root", burst=2, priority=1)
        memory.create("b", PAGE_SIZE, "normal", "root", burst=2, priority=1)
        commands = MemoryCommands(memory, 0, False)
        output = StringIO()
        with redirect_stdout(output):
            commands.execute(["schedule", "--quantum", "1ms"])
            commands.execute(["memory_status", "--virtual"])
        result = output.getvalue()
        self.assertIn("NOVO -> PRONTO", result)
        self.assertIn("PAGE FAULT", result)
        self.assertIn("WT 1 ms | TAT 3 ms", result)
        self.assertIn("Trocas de contexto: 3", result)
        self.assertIn("F4: PID 1/P0", result)
        self.assertIn("Molduras dinâmicas: 2 ocupadas, 0 livres", result)

    def test_io_blocks_and_cpu_utilization_counts_idle_time(self):
        memory = simulator()
        memory.create("io", PAGE_SIZE, "normal", "root", burst=2,
                      syscall_at=1, io_duration=3)
        scheduler = MemoryCommands(memory, 0, False).scheduler
        result = scheduler.run(1)
        self.assertIn("EXECUTANDO -> BLOQUEADO", result)
        self.assertIn("CPU ociosa aguardando E/S", result)
        self.assertIn("TAT 5 ms", result)
        self.assertIn("CPU ocupada: 2 ms / 5 ms (40.0%)", result)

    def test_mutex_contends_per_thread_and_hands_off_on_unlock(self):
        memory = simulator()
        memory.create("threads", PAGE_SIZE, "normal", "root", burst=5)
        scheduler = MemoryCommands(memory, 0, False).scheduler
        scheduler.add_thread_event("threads", "T1", "Buffer", 1, "lock")
        scheduler.add_thread_event("threads", "T2", "Buffer", 2, "lock")
        scheduler.add_thread_event("threads", "T1", "Buffer", 4, "unlock")
        result = scheduler.run(5)
        self.assertIn("thread T2 -> BLOQUEADO", result)
        self.assertNotIn("todas as threads aguardam mutex", result)
        self.assertIn("BLOQUEADO -> PRONTO; mutex transferido", result)
        self.assertIn("EXECUTANDO -> CONCLUÍDO", result)
        self.assertEqual(memory.lookup("threads").state, "CONCLUÍDO")

    def test_cli_accepts_documented_syscall_profile(self):
        memory = simulator()
        commands = MemoryCommands(memory, 0, False)
        output = StringIO()
        with redirect_stdout(output):
            commands.execute(["create_process", "--name", "web", "--burst", "8ms",
                              "--priority", "1", "--syscall",
                              "read_disk at 3ms (duration: 4ms)"])
        process = memory.lookup("web")
        self.assertEqual((process.syscall_at, process.io_duration), (3, 4))
        self.assertEqual(process.state, "NOVO")


if __name__ == "__main__":
    unittest.main()
