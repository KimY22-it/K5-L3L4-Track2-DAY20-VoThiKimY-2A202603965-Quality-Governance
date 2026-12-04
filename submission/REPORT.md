# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên lô tích hợp, Q01 (accuracy) có 32/4.054 đơn vị lỗi và Q02 (consistency) có 8/2.000, cả hai trả `HOLD`. Q03 (completeness) có 9/4.252 và Q04 (validity) có 27/4.252, cả hai trả `QUARANTINE`. Q05 (uniqueness) có 162/4.090 và trả `WARN`, còn Q06 (timeliness) có 60/4.252 lỗi nhưng vẫn `PASS` vì 98,59% lần nhận đúng hạn, trên ngưỡng 95%. Nếu cấu hình Q05 trả `HOLD` khi dưới ngưỡng, lỗi trùng sẽ tự đủ để giữ lô, kể cả khi Q01 và Q02 đạt. Gold so số hàng và số tiền theo cutoff, ngày đơn, vùng và tiền tệ vì các chênh lệch giữa nhóm có thể bù trừ trong tổng lô. Trong ca hold, O-1042 có 240.000 VND ở Silver và 480.000 VND ở ứng viên Gold, lệch 240.000 VND.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

`results/quarantine.jsonl` ghi `Q01 / ACCURACY_MISMATCH` cho `orders:0:816` và trỏ tới dòng 817 của tệp sự kiện tích hợp. Dòng đó là đơn `O-00141`, `source_seq=2`, trạng thái `paid` và số tiền nguyên 261.500 VND, nên qua Q04. Ledger ghi 261.000 VND cho cùng khóa, vì vậy Q01 phát hiện lệch 500 VND. Q04 kiểm kiểu và miền giá trị, còn Q01 đối chiếu số tiền với nguồn có thẩm quyền như sổ giao dịch của hệ thống thanh toán, ghép theo khóa giao dịch hoặc khóa đơn kèm phiên bản đã thống nhất.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

JUnit ghi `BREAKING_REQUIRES_MAJOR` cho ca đổi tên chỉ tăng minor vì consumer mất cột `status`. Ca major thiếu duyệt bị chặn với `MISSING_CONSUMER_APPROVAL`, còn ca major đủ duyệt và đạt fixture trả `MIGRATION_VERIFIED`. Đề xuất thêm `order_status` dạng optional ở 1.5.0, giữ song song hai cột ít nhất một chu kỳ phát hành và cho đến khi cả ba consumer xác nhận chuyển xong, rồi bỏ `status` ở 2.0.0. Trước khi phát hành 2.0.0, cần phê duyệt của `revenue_dashboard`, `cancel_training_set` và `orders_agent` cho đúng phiên bản và SHA-256 của candidate.

RACI đổi hợp đồng — **A** `orders_owner`; **R** `orders_steward`, `platform_custodian`; **C** `privacy_officer`, `revenue_dashboard`, `cancel_training_set`, `orders_agent`.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Run `normalize_orders` trong ca deck có ID `7924f02e-8cad-5692-bb04-7b3993fccb16` và input Bronze mang phiên bản `delta:14`. Đường truy là `source.orders/status` → `bronze.order_events/after.status` → `silver.orders/status` → `serving.orders_agent/order_status`. Coverage 2/3 xác nhận tác động từ Bronze đến view, còn từ nguồn đến view là `POSSIBLE_IMPACT` vì thiếu cạnh đầu. Cặp `START` và `COMPLETE` của `ingest_orders` trong cùng lô, với facet cấp cột ghi cạnh nguồn đến Bronze, bổ sung bằng chứng để ca full đạt 3/3 và trả `CONFIRMED_IMPACT`.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

Audit ghi `req-01` là `ALLOW_REGION` với 1 truy vấn và 1 hàng NORTH có email đã che, còn `req-03` là `REGION_DENIED` vì agent NORTH yêu cầu SOUTH và thực hiện 0 truy vấn. Bộ mẫu công khai có 78 span đúng, 0 báo nhầm, 0 bỏ sót và `errors=[]`. Nhãn `restricted` và danh sách cột cho phép vẫn bảo vệ họ tên, email, điện thoại và số định danh khi detector bỏ sót, nhưng ghi chú tự do vẫn phụ thuộc vào khả năng nhận diện span. Với dữ liệu thật, các trường trên và mã khách hàng có thể nối với hồ sơ cá nhân cần được bảo vệ theo Điều 2 khoản 1 Luật 91/2025/QH15 và Điều 3 khoản 1, 7, 11 Nghị định 356/2025/NĐ-CP. View giảm phạm vi đọc theo vùng và giới hạn cột, nhưng email đã che hoặc mã đơn vẫn có thể giúp liên kết với dữ liệu khác theo tiêu chí nhận diện ở Điều 2 khoản 11 của Luật. Theo đề xuất vận hành trong [LEGAL_NOTES](../docs/LEGAL_NOTES.md), giữ quarantine tối đa 30 ngày để đối soát và phát lại, xóa sớm khi xong mục đích và ghi nhận lý do, người phê duyệt nếu cần giữ theo ngoại lệ, phù hợp với nguyên tắc lưu giữ tại Điều 3 khoản 4 và Điều 14 của Luật.
