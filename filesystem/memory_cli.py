"""Comandos da Etapa 4 no terminal compartilhado com arquivos e E/S."""
import re

from .cli import Parser, parse_size
from .core import FileSystemError
from .process_scheduler import ProcessScheduler


HELP = """
Comandos de memória
  create_process --name NOME [--size TAMANHO] [--type critical|normal]
                 [--burst MS] [--priority N] [--syscall-at MS --io-duration MS | --syscall random]
  terminate_process --name NOME
  schedule --quantum MS
  thread_event --process NOME --thread T1 --mutex NOME --at MS --action lock|unlock
  mutex_lock --process NOME --thread THREAD --mutex NOME
  mutex_unlock --mutex NOME
  translate_address --process NOME [--page N] [--offset BYTES]
  execute_step --process NOME --instruction "LOAD_DATA Página N"
  execute_step --process NOME --instruction "STORE_DATA Página N VALOR"
  memory_status [--reserved | --virtual]
  memory_compact --reserved"""


def parse_milliseconds(value):
    text = value.strip().lower()
    if text.endswith("ms"):
        text = text[:-2].strip()
    try:
        return int(text)
    except ValueError as error:
        raise ValueError(f"duração inválida: {value!r}; use milissegundos inteiros") from error


class MemoryCommands:
    def __init__(self, memory, report_every, security):
        self.memory = memory
        self.report_every = report_every
        self.security = security
        self.scheduler = ProcessScheduler(memory)
        self.steps = 0
        self.parser = Parser(prog="memória", add_help=False)
        commands = self.parser.add_subparsers(dest="command", required=True)
        create = commands.add_parser("create_process", add_help=False)
        create.add_argument("--name", required=True)
        create.add_argument("--size", type=parse_size, default=4096)
        create.add_argument("--type", choices=("critical", "normal"), default="normal")
        create.add_argument("--burst", type=parse_milliseconds, default=1)
        create.add_argument("--priority", type=int, default=1)
        create.add_argument("--syscall-at", type=parse_milliseconds)
        create.add_argument("--io-duration", type=parse_milliseconds, default=0)
        create.add_argument("--syscall", help='random ou "read_disk at 3ms (duration: 4ms)"')
        schedule = commands.add_parser("schedule", add_help=False)
        schedule.add_argument("--quantum", type=parse_milliseconds, required=True)
        event = commands.add_parser("thread_event", add_help=False)
        event.add_argument("--process", required=True)
        event.add_argument("--thread", required=True)
        event.add_argument("--mutex", required=True)
        event.add_argument("--at", type=int, required=True)
        event.add_argument("--action", choices=("lock", "unlock"), required=True)
        lock = commands.add_parser("mutex_lock", add_help=False)
        lock.add_argument("--process", required=True)
        lock.add_argument("--thread", required=True)
        lock.add_argument("--mutex", required=True)
        unlock = commands.add_parser("mutex_unlock", add_help=False)
        unlock.add_argument("--mutex", required=True)
        terminate = commands.add_parser("terminate_process", add_help=False)
        terminate.add_argument("--name", required=True)
        translate = commands.add_parser("translate_address", add_help=False)
        translate.add_argument("--process", required=True)
        translate.add_argument("--page", type=int)
        translate.add_argument("--offset", type=int, default=0)
        step = commands.add_parser("execute_step", add_help=False)
        step.add_argument("--process", required=True)
        step.add_argument("--instruction", required=True)
        status = commands.add_parser("memory_status", add_help=False)
        area = status.add_mutually_exclusive_group()
        area.add_argument("--reserved", action="store_true")
        area.add_argument("--virtual", action="store_true")
        compact = commands.add_parser("memory_compact", add_help=False)
        compact.add_argument("--reserved", required=True, action="store_true")
        self.names = set(commands.choices)

    def execute(self, words):
        args = self.parser.parse_args(words)
        cmd = args.command
        memory = self.memory
        fs = memory.fs
        owner = fs.user if self.security else "root"
        if self.security and not owner:
            raise FileSystemError("Faça login para usar os comandos de memória.")
        if cmd == "memory_status":
            if self.security and not args.virtual:
                fs.require_root(cmd)
            if not args.virtual:
                print(memory.reserved_status())
            if not args.reserved:
                print(memory.virtual_status())
            return
        if cmd == "schedule":
            print(self.scheduler.run(args.quantum))
            return
        if cmd == "thread_event":
            process = memory.lookup(args.process)
            if self.security and process.owner != owner:
                fs.require_root(cmd)
            print(self.scheduler.add_thread_event(args.process, args.thread, args.mutex,
                                                  args.at, args.action))
            return
        if cmd == "mutex_lock":
            process = memory.lookup(args.process)
            if self.security and process.owner != owner:
                fs.require_root(cmd)
            print(self.scheduler.mutex_try(args.process, args.thread, args.mutex))
            return
        if cmd == "mutex_unlock":
            if self.security:
                fs.require_root(cmd)
            print(self.scheduler.mutex_release(args.mutex))
            return
        if cmd == "memory_compact":
            if self.security:
                fs.require_root(cmd)
            print(memory.compact())
        elif cmd == "create_process":
            if self.security and args.type == "critical":
                fs.require_root(cmd)
            syscall_at, io_duration, random_io = args.syscall_at, args.io_duration, False
            if args.syscall:
                if args.syscall.strip().lower() == "random":
                    if syscall_at is not None:
                        raise FileSystemError("Escolha syscall aleatória ou agendada, não ambas.")
                    random_io = True
                else:
                    match_io = re.fullmatch(
                        r"[\w.-]+\s+at\s+(\d+)\s*ms\s*\(\s*duration\s*:\s*(\d+)\s*ms\s*\)",
                        args.syscall.strip(), re.IGNORECASE)
                    if not match_io or syscall_at is not None:
                        raise FileSystemError('Use --syscall random ou --syscall "read_disk at 3ms (duration: 4ms)".')
                    syscall_at, io_duration = int(match_io[1]), int(match_io[2])
            if syscall_at is None and io_duration and not random_io:
                raise FileSystemError("--io-duration exige --syscall-at ou um perfil --syscall completo.")
            print(memory.create(args.name, args.size, args.type, owner, args.burst, args.priority,
                                syscall_at, io_duration, random_io))
        else:
            process = memory.lookup(args.name if cmd == "terminate_process" else args.process)
            if self.security and process.owner != owner:
                fs.require_root(cmd)
            if cmd == "terminate_process":
                print(memory.terminate(process))
            elif cmd == "translate_address":
                if process.base is not None:
                    if args.page is not None:
                        raise FileSystemError("Processos segmentados usam --offset, sem --page.")
                    print(memory.translate_segment(process, args.offset))
                else:
                    if args.page is None:
                        raise FileSystemError("Processos paginados exigem --page.")
                    print(memory.access(process, args.page, args.offset))
            else:
                match = re.fullmatch(r"(LOAD_DATA|STORE_DATA)\s+p[áa]gina\s+(\d+)(?:\s+(\d+))?",
                                     args.instruction.strip(), re.IGNORECASE)
                if not match or (match[1].upper() == "STORE_DATA") != (match[3] is not None):
                    raise FileSystemError("Use LOAD_DATA Página N ou STORE_DATA Página N VALOR.")
                value = int(match[3]) if match[3] is not None else None
                print(memory.access(process, int(match[2]), value=value, show_byte=True))
        self.steps += 1
        if self.report_every and self.steps % self.report_every == 0:
            print(f"[Relatório periódico de memória — operação {self.steps}]")
            print(memory.reserved_status(show_map=owner == "root"))
            print(memory.virtual_status())
