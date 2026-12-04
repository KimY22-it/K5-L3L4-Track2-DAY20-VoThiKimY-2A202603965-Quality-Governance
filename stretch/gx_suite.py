from lib.db import STATUSES


def check(rows):
    """Nhận các hàng mẫu trong phạm vi Q03–Q05.
    Trả success boolean của GX Checkpoint.
    Xét cả số tiền sai kiểu và khóa ghép.
    Hai hàng trùng một khóa tạo 1 nhóm lỗi.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch3 s20–s31.
    """
    import great_expectations as gx
    import pandas as pd

    # Capture the source type before pandas can coerce mixed numeric values.
    amounts = [row.get("amount_vnd") for row in rows]
    dataframe = pd.DataFrame({
        "order_id": [row.get("order_id") for row in rows],
        "source_seq": [row.get("source_seq") for row in rows],
        "customer_id": [
            value.strip() or None if isinstance(value, str) else value
            for value in (row.get("customer_id") for row in rows)
        ],
        "amount_is_integer": [type(amount) is int for amount in amounts],
        "amount_vnd": [amount if type(amount) is int else None for amount in amounts],
        "status": [row.get("status") for row in rows],
    })

    context = gx.get_context(mode="ephemeral")
    datasource = context.data_sources.add_pandas(name="orders")
    asset = datasource.add_dataframe_asset(name="quality_scope")
    batch = asset.add_batch_definition_whole_dataframe(name="all_rows")
    suite = context.suites.add(gx.ExpectationSuite(name="q03_q05"))
    expectations = gx.expectations
    suite.add_expectation(expectations.ExpectTableRowCountToBeBetween(min_value=1))
    suite.add_expectation(expectations.ExpectColumnValuesToNotBeNull(column="customer_id"))
    suite.add_expectation(expectations.ExpectColumnValuesToBeInSet(
        column="amount_is_integer", value_set=[True],
    ))
    suite.add_expectation(expectations.ExpectColumnValuesToBeBetween(
        column="amount_vnd", min_value=0,
    ))
    suite.add_expectation(expectations.ExpectColumnValuesToNotBeNull(column="status"))
    suite.add_expectation(expectations.ExpectColumnValuesToBeInSet(
        column="status", value_set=sorted(STATUSES),
    ))
    suite.add_expectation(expectations.ExpectCompoundColumnsToBeUnique(
        column_list=["order_id", "source_seq"], ignore_row_if="never",
    ))
    validation = context.validation_definitions.add(
        gx.ValidationDefinition(name="validate_orders", data=batch, suite=suite)
    )
    checkpoint = context.checkpoints.add(
        gx.Checkpoint(name="orders_quality", validation_definitions=[validation])
    )
    return checkpoint.run(batch_parameters={"dataframe": dataframe}).success
