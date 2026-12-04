"""S12: nối dataset Gold với lần huấn luyện MLflow (Track 5 / Module 6).

MLflow 3 chưa phát OpenLineage, nên lab nối hai phía bằng tay: tag trên run MLflow mang digest
snapshot Gold, và sự kiện OpenLineage của job huấn luyện mang facet "mlflow" trỏ về run đó.
"""

from lib.clock import parse_utc, run_id
from lib.io import canonical
from lib.runevent import dataset, to_wire
from lib.types import DatasetRef, RunContext
from stretch.ol_facets import MLFLOW_SCHEMA, NAMESPACE, PRODUCER

TRAIN_JOB = "train_cancel_model"


def training_run_record(gate: dict, snapshot: dict, params: dict) -> dict:
    """Nhận kết quả cổng {"decision": "PUBLISH" | "HOLD", "reason", "candidate_id"},
    snapshot Gold {"name", "version", "sha256", "rows"} và tham số huấn luyện.
    Cổng không PUBLISH: trả {"allowed": False, "reason": "GATE_" + decision, "tags": {}}.
    Ngược lại trả:
    {"allowed": True, "reason": None,
     "tags": {"lineage.dataset_name", "lineage.dataset_version", "lineage.dataset_sha256",
              "lineage.gate_decision", "lineage.candidate_id"},
     "dataset": {"name", "digest": 16 ký tự đầu của sha256, "context": "training", "rows"},
     "params": params}
    Giá trị tag là chuỗi (MLflow lưu tag dạng chuỗi).
    """
    decision = gate["decision"]
    if decision != "PUBLISH":
        return {"allowed": False, "reason": f"GATE_{decision}", "tags": {}}

    return {
        "allowed": True,
        "reason": None,
        "tags": {
            "lineage.dataset_name": str(snapshot["name"]),
            "lineage.dataset_version": str(snapshot["version"]),
            "lineage.dataset_sha256": str(snapshot["sha256"]),
            "lineage.gate_decision": decision,
            "lineage.candidate_id": str(gate["candidate_id"]),
        },
        "dataset": {
            "name": snapshot["name"],
            "digest": snapshot["sha256"][:16],
            "context": "training",
            "rows": snapshot["rows"],
        },
        "params": dict(params),
    }


def training_event(record: dict, mlflow_run_id: str, experiment: str, event_time: str) -> dict:
    """Nhận record cho phép huấn luyện, run_id MLflow, tên experiment và eventTime UTC.
    Trả RunEvent COMPLETE cho job TRAIN_JOB:
    - runId = run_id(dataset_version, TRAIN_JOB) từ lib.clock.
    - input là dataset Gold (namespace NAMESPACE) với facet version = dataset_version
      (dùng lib.runevent.dataset_version_facet).
    - run.facets.mlflow = {"_producer": PRODUCER, "_schemaURL": MLFLOW_SCHEMA,
      "runId": mlflow_run_id, "experiment": experiment, "datasetDigest": digest}.
    - outputs rỗng. validate_full phải qua.
    record không cho phép thì ném ValueError.
    """
    if not record["allowed"]:
        raise ValueError("Cổng chưa cho phép ghi sự kiện huấn luyện")

    version = record["tags"]["lineage.dataset_version"]
    source = dataset(DatasetRef(NAMESPACE, record["dataset"]["name"], version))
    context = RunContext(run_id(version, TRAIN_JOB), TRAIN_JOB, parse_utc(event_time))
    event = to_wire(context, "COMPLETE", [source], [])
    event["run"]["facets"]["mlflow"] = {
        "_producer": PRODUCER,
        "_schemaURL": MLFLOW_SCHEMA,
        "runId": mlflow_run_id,
        "experiment": experiment,
        "datasetDigest": record["dataset"]["digest"],
    }
    return event


def log_to_mlflow(record: dict, tracking_uri: str, experiment: str) -> str:
    """Tùy chọn, cần extra obs (mlflow-skinny + sqlalchemy/alembic cho backend sqlite).
    Từ chối (ValueError) nếu record không allowed. Ghi một run MLflow:
    log_params(record["params"]), set_tags(record["tags"]) và một dataset input dùng
    mlflow.entities.Dataset(name, digest, source_type, source) + DatasetInput với InputTag
    "mlflow.data.context" = record["dataset"]["context"], gửi qua MlflowClient.log_inputs.
    (mlflow.data.MetaDataset cần mlflow.types/numpy nên không chạy với bản skinny.)
    Trả run_id. Không gọi mạng ngoài: tracking_uri là sqlite cục bộ trong bài kiểm.
    """
    if not record["allowed"]:
        raise ValueError("Cổng chưa cho phép ghi run huấn luyện")
    if not tracking_uri.startswith("sqlite:///"):
        raise ValueError("S12 dùng tracking URI SQLite cục bộ")

    from mlflow.entities import Dataset, DatasetInput, InputTag, Param
    from mlflow.tracking import MlflowClient

    client = MlflowClient(tracking_uri=tracking_uri)
    existing = client.get_experiment_by_name(experiment)
    experiment_id = existing.experiment_id if existing else client.create_experiment(experiment)
    metadata = record["dataset"]
    source = Dataset(
        name=metadata["name"],
        digest=metadata["digest"],
        source_type="gold_snapshot",
        source=canonical({"version": record["tags"]["lineage.dataset_version"]}),
        profile=canonical({"num_rows": metadata["rows"]}),
    )
    dataset_input = DatasetInput(source, tags=[InputTag("mlflow.data.context", metadata["context"])])
    parameters = [Param(name, str(value)) for name, value in record["params"].items()]
    identifier = client.create_run(experiment_id, tags=record["tags"]).info.run_id
    try:
        client.log_batch(identifier, params=parameters)
        client.log_inputs(identifier, datasets=[dataset_input])
    except Exception:
        client.set_terminated(identifier, status="FAILED")
        raise
    client.set_terminated(identifier, status="FINISHED")
    return identifier
