package com.reviewrag.gateway.service;

import com.reviewrag.gateway.dto.ChatSessionResponse;
import com.reviewrag.gateway.dto.MessageResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;

import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.List;

/**
 * 会话与消息的 MySQL 读写（JdbcTemplate）。
 */
@Service
public class ChatHistoryService {

    private final JdbcTemplate jdbcTemplate;

    public ChatHistoryService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public ChatSessionResponse createSession(Long userId, Long knowledgeBaseId, String title) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement ps = connection.prepareStatement(
                    "INSERT INTO chat_sessions (user_id, knowledge_base_id, title) VALUES (?, ?, ?)",
                    Statement.RETURN_GENERATED_KEYS);
            ps.setLong(1, userId);
            ps.setLong(2, knowledgeBaseId);
            ps.setString(3, title);
            return ps;
        }, keyHolder);
        Number key = keyHolder.getKey();
        Long id = key == null ? null : key.longValue();
        return new ChatSessionResponse(id, userId, knowledgeBaseId, title);
    }

    public void saveMessage(Long sessionId, String role, String content, String citationsJson) {
        jdbcTemplate.update(
                "INSERT INTO chat_messages (session_id, role, content, citations_json) VALUES (?, ?, ?, ?)",
                sessionId, role, content, citationsJson);
    }

    public List<MessageResponse> listMessages(Long sessionId) {
        return jdbcTemplate.query(
                "SELECT id, role, content, citations_json, created_at FROM chat_messages "
                        + "WHERE session_id = ? ORDER BY id",
                (rs, rowNum) -> new MessageResponse(
                        rs.getLong("id"),
                        rs.getString("role"),
                        rs.getString("content"),
                        rs.getString("citations_json"),
                        rs.getTimestamp("created_at").toLocalDateTime()),
                sessionId);
    }
}
