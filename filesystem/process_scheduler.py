"""Escalonador Priority-RR com E/S temporizada e eventos de mutex."""
from collections import defaultdict, deque

from .core import FileSystemError


class ProcessScheduler:
    def __init__(self, memory):
        self.memory = memory
        self.mutex_owner = {}  # mutex -> (PID, thread)
        self.mutex_waiters = defaultdict(deque)
        self.thread_events = []  # (instante global, PID, thread, mutex, ação)
        self.thread_states = {}  # (PID, thread) -> PRONTO|BLOQUEADO|CONCLUÍDO

    def add_thread_event(self, process_name, thread, mutex, at, action):
        p = self.memory.lookup(process_name)
        if at < 0 or action not in ("lock", "unlock") or not thread.strip() or not mutex.strip():
            raise FileSystemError("Evento de thread inválido: instante >= 0, ação lock|unlock e nomes obrigatórios.")
        self.thread_events.append((at, p, thread, mutex, action))
        self.thread_events.sort(key=lambda event: event[0])
        return f"Evento registrado: t={at}ms, PID {p.pid}, thread {thread}, {action}({mutex})."

    def _wake_io(self, time, blocked, queues, log):
        for end, p in list(blocked):
            if end <= time:
                blocked.remove((end, p))
                if p.state == "BLOQUEADO" and p.block_reason == "E/S":
                    p.block_reason = None
                    if p.cpu_used >= p.burst:
                        p.state, p.finish = "CONCLUÍDO", time
                        self._release_process_mutexes(p, time, queues, log)
                        log.append(f"[{time}ms] PID {p.pid}: BLOQUEADO -> CONCLUÍDO (E/S concluída)")
                    else:
                        p.state = "PRONTO"
                        queues[p.priority].append(p)
                        log.append(f"[{time}ms] PID {p.pid}: BLOQUEADO -> PRONTO (E/S concluída)")

    def _release_process_mutexes(self, p, time, queues, log):
        for mutex, owner in list(self.mutex_owner.items()):
            if owner[0] != p.pid:
                continue
            self.mutex_owner.pop(mutex)
            log.append(f"[{time}ms] Mutex {mutex!r} liberado pelo encerramento do PID {p.pid}.")
            if self.mutex_waiters[mutex]:
                waiting, thread = self.mutex_waiters[mutex].popleft()
                self.thread_states[(waiting.pid, thread)] = "PRONTO"
                self.mutex_owner[mutex] = (waiting.pid, thread)
                log.append(f"[{time}ms] PID {waiting.pid}/thread {thread}: BLOQUEADO -> PRONTO; "
                           "mutex transferido.")
                self._refresh_mutex_block(waiting, queues, time, log)

    def _refresh_mutex_block(self, p, queues, time, log):
        states = [state for (pid, _), state in self.thread_states.items() if pid == p.pid]
        runnable_thread = any(state == "PRONTO" for state in states)
        blocked_thread = bool(states) and all(state == "BLOQUEADO" for state in states)
        if blocked_thread and p.state in ("PRONTO", "EXECUTANDO"):
            for queue in queues.values():
                while p in queue:
                    queue.remove(p)
            p.state, p.block_reason = "BLOQUEADO", "Mutex"
            log.append(f"[{time}ms] PID {p.pid}: todas as threads aguardam mutex; processo BLOQUEADO.")
        elif runnable_thread and p.state == "BLOQUEADO" and p.block_reason == "Mutex":
            p.state, p.block_reason = "PRONTO", None
            queues[p.priority].append(p)
            log.append(f"[{time}ms] PID {p.pid}: BLOQUEADO -> PRONTO (há thread liberada).")

    def _events_at(self, time, queues, log):
        ready_events = [e for e in self.thread_events if e[0] <= time]
        self.thread_events = [e for e in self.thread_events if e[0] > time]
        for at, p, thread, mutex, action in ready_events:
            if p.state == "CONCLUÍDO":
                log.append(f"[{time}ms] Evento de {thread} ignorado: PID {p.pid} já foi concluído.")
                continue
            identity = (p.pid, thread)
            if action == "lock":
                self.thread_states.setdefault(identity, "PRONTO")
                holder = self.mutex_owner.get(mutex)
                if holder is None:
                    self.mutex_owner[mutex] = identity
                    log.append(f"[{time}ms] Thread {thread} (PID {p.pid}) adquiriu Mutex {mutex!r}.")
                elif holder == identity:
                    log.append(f"[{time}ms] Thread {thread} já possui Mutex {mutex!r}.")
                else:
                    self.thread_states[identity] = "BLOQUEADO"
                    self.mutex_waiters[mutex].append((p, thread))
                    log.append(f"[{time}ms] Mutex {mutex!r} ocupado por PID {holder[0]}, thread {holder[1]}; "
                               f"thread {thread} -> BLOQUEADO.")
                    self._refresh_mutex_block(p, queues, time, log)
            else:
                if self.mutex_owner.get(mutex) != identity:
                    log.append(f"[{time}ms] Thread {thread} não liberou Mutex {mutex!r}: não é a proprietária.")
                    continue
                self.mutex_owner.pop(mutex)
                self.thread_states[identity] = "PRONTO"
                log.append(f"[{time}ms] Thread {thread} (PID {p.pid}) liberou Mutex {mutex!r}.")
                if self.mutex_waiters[mutex]:
                    waiting, waiting_thread = self.mutex_waiters[mutex].popleft()
                    self.thread_states[(waiting.pid, waiting_thread)] = "PRONTO"
                    self.mutex_owner[mutex] = (waiting.pid, waiting_thread)
                    log.append(f"[{time}ms] PID {waiting.pid}/thread {waiting_thread}: "
                               "BLOQUEADO -> PRONTO; mutex transferido.")
                    self._refresh_mutex_block(waiting, queues, time, log)
                self._refresh_mutex_block(p, queues, time, log)

    def run(self, quantum):
        if quantum <= 0:
            raise FileSystemError("O quantum deve ser positivo.")
        ps = list(self.memory.processes.values())
        if not ps:
            raise FileSystemError("Não há processos para escalonar.")
        queues = defaultdict(deque)
        log = ["--- TRANSIÇÕES E LINHA DO TEMPO DA CPU ---"]
        for p in ps:
            if p.state == "NOVO":
                p.state = "PRONTO"
                log.append(f"[0ms] PID {p.pid}: NOVO -> PRONTO")
            if p.state == "PRONTO":
                queues[p.priority].append(p)

        time = busy = changes = 0
        previous = None
        blocked_io = []
        while any(p.state != "CONCLUÍDO" for p in ps):
            self._wake_io(time, blocked_io, queues, log)
            self._events_at(time, queues, log)
            priorities = sorted(k for k, q in queues.items() if q)
            while priorities and queues[priorities[0]]:
                candidate = queues[priorities[0]][0]
                if candidate.state == "PRONTO":
                    break
                queues[priorities[0]].popleft()
                priorities = sorted(k for k, q in queues.items() if q)
            if not priorities:
                future = [end for end, _ in blocked_io if end > time]
                future += [event[0] for event in self.thread_events if event[0] > time]
                if not future:
                    stuck = ", ".join(f"PID {p.pid} ({p.state}: {p.block_reason or 'sem evento'})"
                                       for p in ps if p.state != "CONCLUÍDO")
                    raise FileSystemError(f"Há processos bloqueados sem evento capaz de liberá-los: {stuck}.")
                next_time = min(future)
                if next_time > time:
                    log.append(f"[{time}ms-{next_time}ms] CPU ociosa aguardando E/S ou evento.")
                    time = next_time
                continue

            p = queues[priorities[0]].popleft()
            if p.state != "PRONTO":
                continue
            if previous is not None and previous != p.pid:
                changes += 1
            p.state = "EXECUTANDO"
            log.append(f"[{time}ms] PID {p.pid}: PRONTO -> EXECUTANDO")
            start, used = time, 0
            while used < quantum and p.cpu_used < p.burst:
                # O tempo em PRONTO é WT; E/S, mutex e CPU ociosa não entram nele.
                for other in ps:
                    if other.state == "PRONTO":
                        other.wait_time += 1
                access_report = None
                if p.base is None and p.slots:
                    page = (p.cpu_used * 7 + p.pid) % len(p.slots)
                    access_report = self.memory.access(p, page)
                p.cpu_used += 1
                used += 1
                busy += 1
                time += 1
                if access_report:
                    log.extend(f"[t={time}ms] {line}" for line in access_report.splitlines())
                self._wake_io(time, blocked_io, queues, log)
                self._events_at(time, queues, log)
                if p.state == "BLOQUEADO":
                    break
                random_fire = (p.random_io and p.syscall_at is None
                               and p.cpu_used == p.random_io_at)
                if p.syscall_at == p.cpu_used or random_fire:
                    p.state, p.block_reason = "BLOQUEADO", "E/S"
                    wake = time + p.io_duration
                    blocked_io.append((wake, p))
                    log.append(f"[{time}ms] PID {p.pid}: EXECUTANDO -> BLOQUEADO (syscall/E/S); "
                               f"retorno em t={wake}ms.")
                    break
                if p.cpu_used >= p.burst:
                    p.state, p.finish = "CONCLUÍDO", time
                    p.block_reason = None
                    self._release_process_mutexes(p, time, queues, log)
                    log.append(f"[{time}ms] PID {p.pid}: EXECUTANDO -> CONCLUÍDO")
                    break
            if p.state == "EXECUTANDO":
                p.state = "PRONTO"
                queues[p.priority].append(p)
                log.append(f"[{time}ms] PID {p.pid}: EXECUTANDO -> PRONTO (quantum expirou)")
            previous = p.pid

        log += ["", "MÉTRICAS FINAIS"]
        total_wait = total_tat = 0
        for p in sorted(ps, key=lambda item: item.pid):
            tat = (p.finish or time) - p.arrival
            total_wait += p.wait_time
            total_tat += tat
            log.append(f"PID {p.pid} ({p.name}) | P{p.priority} | WT {p.wait_time} ms | TAT {tat} ms")
        log.append(f"WT médio: {total_wait / len(ps):.2f} ms | TAT médio: {total_tat / len(ps):.2f} ms")
        utilization = 100 * busy / time if time else 0
        log.append(f"Trocas de contexto: {changes} | CPU ocupada: {busy} ms / {time} ms "
                   f"({utilization:.1f}%)")
        return "\n".join(log)

    def mutex_try(self, process_name, thread, mutex):
        p = self.memory.lookup(process_name)
        holder = self.mutex_owner.get(mutex)
        identity = (p.pid, thread)
        self.thread_states.setdefault(identity, "PRONTO")
        if holder is None:
            self.mutex_owner[mutex] = identity
            return f"Thread {thread} (PID {p.pid}) adquiriu Mutex {mutex!r}."
        if holder == identity:
            return f"Thread {thread} já possui Mutex {mutex!r}."
        self.thread_states[identity] = "BLOQUEADO"
        p.state, p.block_reason = "BLOQUEADO", "Mutex"
        self.mutex_waiters[mutex].append((p, thread))
        return f"Mutex {mutex!r} ocupado por PID {holder[0]}, thread {holder[1]}; PID {p.pid} bloqueado."

    def mutex_release(self, mutex):
        owner = self.mutex_owner.pop(mutex, None)
        if owner is None:
            raise FileSystemError(f"Mutex {mutex!r} está livre.")
        lines = [f"Mutex {mutex!r} liberado por PID {owner[0]}, thread {owner[1]}."]
        if self.mutex_waiters[mutex]:
            p, thread = self.mutex_waiters[mutex].popleft()
            self.thread_states[(p.pid, thread)] = "PRONTO"
            p.state, p.block_reason = "PRONTO", None
            self.mutex_owner[mutex] = (p.pid, thread)
            lines.append(f"Thread {thread} do PID {p.pid} desbloqueada e adquiriu o mutex.")
        return "\n".join(lines)
