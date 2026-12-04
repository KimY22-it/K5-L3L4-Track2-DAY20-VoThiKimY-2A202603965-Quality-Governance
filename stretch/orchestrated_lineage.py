"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra.

Một DAG run có job tên dag_id, jobType DAG. Mỗi task có job tên "{dag_id}.{task_id}", jobType TASK,
và facet parent trỏ về DAG run (root cũng là DAG run). Nhờ đó Marquez/DataHub nối task với DAG.
Hằng số và hàm kiểm nằm ở stretch/ol_facets.py; runId dùng lib.clock.run_id(batch, job).
"""

from collections import defaultdict
from copy import deepcopy
from datetime import timedelta

from lib.clock import parse_utc, run_id
from lib.runevent import dataset, to_wire
from lib.types import DatasetRef, RunContext
from stretch.ol_facets import JOB_TYPE_SCHEMA, NAMESPACE, PARENT_SCHEMA, PRODUCER


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Nhận dag_id, logical_date UTC dạng "...Z", danh sách task theo thứ tự chạy
    [{"task_id", "inputs": [tên dataset], "outputs": [tên dataset]}] và task lỗi (nếu có).
    Trả danh sách RunEvent 2-0-2 theo thứ tự thời gian:
    DAG START, rồi mỗi task START và COMPLETE (task lỗi phát FAIL, các task sau không chạy),
    cuối cùng DAG COMPLETE hoặc FAIL.

    Quy ước:
    - batch = "{dag_id}/{logical_date}"; runId = run_id(batch, tên job).
    - eventTime = logical_date + i giây, i là chỉ số sự kiện trong danh sách (0, 1, 2, ...).
    - job.facets.jobType: processingType "BATCH", integration "AIRFLOW", jobType "DAG" hoặc "TASK".
    - Sự kiện task có run.facets.parent: run.runId và job của DAG, root cũng trỏ về DAG run.
    - Dataset dùng namespace NAMESPACE, facets rỗng. Sự kiện DAG không có inputs/outputs.
    Mọi facet có _producer = PRODUCER và _schemaURL đúng phiên bản. validate_full phải qua.

    Khi bị kẹt, xem docs/STRETCH.md mục S11 và tài liệu Airflow OpenLineage "Job hierarchy".
    """
    start_time = parse_utc(logical_date)
    batch = f"{dag_id}/{logical_date}"
    dag_run = {"runId": run_id(batch, dag_id)}
    dag_job = {"namespace": NAMESPACE, "name": dag_id}
    parent = {
        "_producer": PRODUCER,
        "_schemaURL": PARENT_SCHEMA,
        "run": dag_run,
        "job": dag_job,
        "root": {"run": dag_run.copy(), "job": dag_job.copy()},
    }
    events = []

    def emit(job_name, identifier, event_type, job_type, inputs, outputs):
        event_time = start_time + timedelta(seconds=len(events))
        context = RunContext(identifier, job_name, event_time)
        event = to_wire(context, event_type, inputs, outputs)
        event["job"]["facets"]["jobType"] = {
            "_producer": PRODUCER,
            "_schemaURL": JOB_TYPE_SCHEMA,
            "processingType": "BATCH",
            "integration": "AIRFLOW",
            "jobType": job_type,
        }
        if job_type == "TASK":
            event["run"]["facets"]["parent"] = deepcopy(parent)
        events.append(event)

    emit(dag_id, dag_run["runId"], "START", "DAG", [], [])
    terminal = "COMPLETE"
    for task in tasks:
        task_id = task["task_id"]
        job_name = f"{dag_id}.{task_id}"
        identifier = run_id(batch, job_name)
        inputs = [dataset(DatasetRef(NAMESPACE, name)) for name in task["inputs"]]
        emit(job_name, identifier, "START", "TASK", inputs, [])
        if task_id == failed_task:
            emit(job_name, identifier, "FAIL", "TASK", inputs, [])
            terminal = "FAIL"
            break
        outputs = [dataset(DatasetRef(NAMESPACE, name)) for name in task["outputs"]]
        emit(job_name, identifier, "COMPLETE", "TASK", inputs, outputs)

    emit(dag_id, dag_run["runId"], terminal, "DAG", [], [])
    return events


def derive_task_graph(events: list) -> list:
    """Nhận danh sách sự kiện do dag_run_events tạo.
    Chỉ xét sự kiện COMPLETE của task (có facet parent). Một cạnh nối task A → task B khi một output
    của A là input của B và cả hai cùng DAG run. Trả [{"upstream", "downstream", "dataset"}]
    với upstream/downstream là tên job, sắp theo (upstream, downstream, dataset).
    """
    producers = defaultdict(set)
    edges = set()
    for event in sorted(events, key=lambda item: parse_utc(item["eventTime"])):
        parent = event["run"]["facets"].get("parent")
        if event["eventType"] != "COMPLETE" or not parent:
            continue
        dag_run_id = parent["run"]["runId"]
        job_name = event["job"]["name"]
        for source in event["inputs"]:
            key = (dag_run_id, source["namespace"], source["name"])
            for upstream in producers[key] - {job_name}:
                edges.add((upstream, job_name, source["name"]))
        for output in event["outputs"]:
            key = (dag_run_id, output["namespace"], output["name"])
            producers[key].add(job_name)

    return [
        {"upstream": upstream, "downstream": downstream, "dataset": name}
        for upstream, downstream, name in sorted(edges)
    ]
