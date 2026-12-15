-- Rollback 0003_ai.sql (chỉ xoá 2 bảng additive vừa tạo, không đụng bảng khác).
DROP TABLE IF EXISTS core.blog_ai_drafts;
DROP TABLE IF EXISTS core.ai_provider_accounts;
