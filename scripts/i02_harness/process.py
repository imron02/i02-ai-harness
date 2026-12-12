from contextlib import suppress
import os
import selectors
import signal
import subprocess
import time


def _stop(process):
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def run_phase(command, args, project, input_data=None, log_path=None, env=None, timeout=None,
              output_limit=1024 * 1024, cancelled=None, exchange=None):
    log = open(log_path, "xb", opener=_private_log) if log_path else subprocess.DEVNULL
    try:
        with subprocess.Popen([command, *args], cwd=project, env=env,
                              stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=log, start_new_session=True) as process:
            try:
                output = _exchange(process, input_data, timeout, output_limit, cancelled, exchange)
            except BaseException:
                _stop(process)
                raise
            return {"code": process.returncode, "output": output.decode("utf-8", errors="replace")}
    finally:
        if log_path:
            log.close()


def _private_log(path, flags):
    return os.open(path, flags, 0o600)


def _exchange(process, input_data, timeout, output_limit, cancelled, exchange):
    deadline = time.monotonic() + timeout if timeout is not None else float("inf")
    output = bytearray()
    pending_input = memoryview(input_data or b"")
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        if pending_input:
            os.set_blocking(process.stdin.fileno(), False)
            selector.register(process.stdin, selectors.EVENT_WRITE)
        elif process.stdin:
            process.stdin.close()
        while selector.get_map() or process.poll() is None:
            if cancelled and cancelled():
                raise InterruptedError("Run cancelled.")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Phase terminated by timeout.")
            for key, _ in selector.select(min(0.1, remaining)):
                stream = key.fileobj
                if stream is process.stdout:
                    output_chunk = os.read(key.fd, 65536)
                    if len(output) + len(output_chunk) > output_limit:
                        raise ValueError("Phase reply exceeded its output limit.")
                    output.extend(output_chunk)
                    if output_chunk:
                        if exchange:
                            finished, reply = exchange(output_chunk)
                            if finished:
                                _stop(process)
                                return output
                            if reply:
                                pending_input = memoryview(bytes(pending_input) + reply)
                                if process.stdin not in (entry.fileobj for entry in selector.get_map().values()):
                                    selector.register(process.stdin, selectors.EVENT_WRITE)
                        continue
                else:
                    try:
                        pending_input = pending_input[os.write(key.fd, pending_input):]
                    except BrokenPipeError:
                        pending_input = pending_input[len(pending_input):]
                    except BlockingIOError:
                        continue
                    if pending_input:
                        continue
                selector.unregister(stream)
                if stream is not process.stdin or not exchange:
                    stream.close()
    process.wait()
    return output
