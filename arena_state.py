import threading

_STATE_LOCK = threading.RLock()
ACTIVE_CHANNELS: set[int] = set()
STOP_REQUESTS: set[int] = set()


class ChannelGuard:
    def __init__(self, channel_id: int):
        self.channel_id = channel_id
        self.acquired = False

    def __enter__(self) -> bool:
        if not self.channel_id:
            return False
        with _STATE_LOCK:
            if self.channel_id in ACTIVE_CHANNELS:
                self.acquired = False
                return False
            ACTIVE_CHANNELS.add(self.channel_id)
            STOP_REQUESTS.discard(self.channel_id)
            self.acquired = True
            return True

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.acquired:
            with _STATE_LOCK:
                ACTIVE_CHANNELS.discard(self.channel_id)
                STOP_REQUESTS.discard(self.channel_id)
        return False


def stop_channel_game(channel_id: int) -> bool:
    with _STATE_LOCK:
        if channel_id in ACTIVE_CHANNELS:
            STOP_REQUESTS.add(channel_id)
            return True
        return False


def _is_stop_requested(channel_id: int) -> bool:
    with _STATE_LOCK:
        return channel_id in STOP_REQUESTS


def clear_stop_request(channel_id: int) -> None:
    with _STATE_LOCK:
        STOP_REQUESTS.discard(channel_id)