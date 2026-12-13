from threading import Thread

import pytest

from stellar_analytics.server import Dashboard


@pytest.fixture
def url():
    with Dashboard(0) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()
