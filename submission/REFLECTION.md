# Phản tư kỹ thuật

| Nội dung | Ghi nhận |
|---|---|
| Một quyết định kỹ thuật đã đổi sau phép kiểm. Ghi tên phép kiểm và thay đổi. | Khi đối chiếu ca `test_q01_unmatched_reference_is_violation`, phần lọc mẫu `WHERE FALSE` được thay bằng điều kiện bắt cả thiếu dòng ledger lẫn lệch số tiền, đồng thời giữ `LEFT JOIN` để đơn thiếu đối chứng vẫn được tính. Lần chạy công khai CP1 đã qua 13 test. |
| Một giới hạn còn lại và tình huống ảnh hưởng đến kết quả. | Detector dựa trên mẫu ký tự. `results/pii.json` ghi precision và recall đều bằng 1 trên bộ công khai, nhưng một định danh viết khác mẫu trong ghi chú có thể lọt qua bước che và đi vào view. |
| Mức dùng AI theo RULES, công cụ và phần đã dùng nếu có, cùng cách tự kiểm. | Dùng Codex để giải thích bài lab. Đã chạy `python run.py check` cho CP1, CP2, CP3 trong terminal và kiểm đầu ra `HOLD`/`PUBLISH` của CP2. |
