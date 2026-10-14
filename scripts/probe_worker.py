import socket
from app.worker import celery_app

assert celery_app.conf.broker_url == "redis://redis:6379/0"
assert celery_app.conf.result_backend is None
assert not celery_app.conf.beat_schedule
name = "salon@" + socket.gethostname()
inspect = celery_app.control.inspect(destination=[name], timeout=10)
assert inspect.ping() == {name: {"ok": "pong"}}
assert [queue["name"] for queue in inspect.active_queues()[name]] == ["salon"]
assert inspect.registered()[name] == []
print("PASS worker |", name, "addressed pong, salon queue, no application tasks")
