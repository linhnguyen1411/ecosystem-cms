-- Rollback migration 0002_chat.sql (chỉ xoá 2 bảng chat mới thêm, không đụng schema public).
DROP TABLE IF EXISTS core.chat_messages;
DROP TABLE IF EXISTS core.public_chat_guests;
