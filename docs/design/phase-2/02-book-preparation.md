# Feature 2.2: Chuẩn bị bản dịch (tóm tắt, thuật ngữ, xưng hô, văn phong)

Trạng thái: **Đã làm (10/12/2026).** AI tự quyết theo yêu cầu "build production luôn". Quyết định và phương án bị loại: `docs/DECISIONS.md`, mục "Feature 2.2".

## 1. Mục tiêu

Trước khi dịch, hệ thống tự tạo bộ ghi chú cho cuốn sách để bản dịch nhất quán:

- **Tóm tắt** (tiếng Việt) và **danh sách nhân vật** (tên, giới tính, vai trò), từ web (SearXNG) nếu được bật, nếu không thì từ chính nội dung sách.
- **Thuật ngữ**: tên riêng và thuật ngữ lặp lại, kèm bản dịch bắt buộc.
- **Xưng hô** (chỉ sách văn học): cặp người nói → người nghe, tự xưng và gọi người nghe.
- **Văn phong** (chỉ sách văn học): vài dòng hướng dẫn giọng văn.

Người dùng xem và sửa mọi thứ ở trang **Ghi chú dịch**; có thể bắt pipeline dừng lại chờ duyệt trước khi dịch.

## 2. Luồng

```
extract → prepare (bỏ qua nếu books.prepared_at đã có) → [dừng chờ duyệt nếu review_glossary] → translate → render
```

Activity `prepare_book` (`abt_library/activities.py`, logic ở `services/preparation.py`):

1. `WebResearcher` (nếu `web_research`): tìm SearXNG theo tên + tác giả, xếp hạng domain, lấy tối đa `max_pages` trang bằng trafilatura. Kết quả cache trong `book_briefs`.
2. `Preparer.brief`: model viết tóm tắt + nhân vật từ nội dung web và đoạn đầu sách.
3. `Preparer.terms`: trích thuật ngữ theo từng đoạn (`chunk_chars`, tối đa `max_chunks`), đếm tần suất, giữ `min_term_count`+, tối đa `max_terms`, dịch theo lô `term_batch`. Bỏ qua thuật ngữ người dùng đã nhập.
4. Sách văn học: `address` (theo các cặp nhân vật cùng xuất hiện) và `style`.
5. `NotesStore.save_preparation`: thay mục `auto`, giữ mục `manual`.

Tiến độ báo qua heartbeat và `progress_done/total`. Token dùng được cộng vào bảng `jobs`.

## 3. Dữ liệu (migration `0002_book_preparation`)

- `books`: `web_research`, `review_glossary`, `prepared_at`.
- `glossary_terms`: `kind`, `origin`.
- Bảng mới: `book_profiles`, `address_terms`, `book_briefs`.

## 4. Prompt dịch

`translation.yaml` lên `prompt_version: app-2`. Đầu prompt người dùng có khối `{notes}`: tóm tắt, văn phong, và tối đa 8 cặp xưng hô có nhân vật xuất hiện trong lô. Ghi chú nằm trong khóa cache, nên sửa ghi chú sẽ dịch lại các đoạn sau.

## 5. API

| Method | Đường dẫn | Việc làm |
| --- | --- | --- |
| GET/PUT | `/api/books/{id}/notes` | Đọc toàn bộ ghi chú; sửa tóm tắt, văn phong |
| POST | `/api/books/{id}/notes/address` | Thêm/sửa cặp xưng hô (thành `manual`) |
| DELETE | `/api/books/{id}/notes/address/{address_id}` | Xóa cặp xưng hô |
| POST | `/api/books/{id}/notes/prepare` | Chuẩn bị lại rồi dịch lại toàn bộ |

Thuật ngữ dùng API glossary sẵn có.

## 6. Giao diện

- Hộp Thêm sách: công tắc "Tra cứu web" (mặc định bật), "Duyệt thuật ngữ trước khi dịch" (mặc định tắt).
- Thư viện: bước "Đang chuẩn bị"; trạng thái "Chờ duyệt ghi chú dịch" kèm liên kết; menu "Ghi chú dịch".
- Trang `#/books/<id>/notes`: 4 tab, nút "Duyệt và bắt đầu dịch", "Chuẩn bị lại".
- Màn duyệt: nút "Ghi chú dịch".

## 7. Cấu hình

`app.yaml` mục `preparation` (URL SearXNG `${ABT_SEARXNG_URL}`, giới hạn, prompt, `timeout_s`). Docker: service `searxng` với `infrastructure/searxng/settings.yml`, secret `SEARXNG_SECRET` trong `.env`.
