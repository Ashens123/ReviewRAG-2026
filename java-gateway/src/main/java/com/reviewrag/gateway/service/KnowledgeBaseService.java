package com.reviewrag.gateway.service;

import com.reviewrag.gateway.dto.DocumentResponse;
import com.reviewrag.gateway.dto.KnowledgeBaseRequest;
import com.reviewrag.gateway.dto.KnowledgeBaseResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;

import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.List;

/**
 * 知识库与文档的 MySQL 读写。
 */
@Service
public class KnowledgeBaseService {

    private final JdbcTemplate jdbcTemplate;

    public KnowledgeBaseService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public List<KnowledgeBaseResponse> listKnowledgeBases() {
        return jdbcTemplate.query(
                "SELECT kb.id, kb.course_id, kb.name, kb.description, kb.created_at, "
                        + "COUNT(d.id) AS document_count "
                        + "FROM knowledge_bases kb "
                        + "LEFT JOIN documents d ON d.knowledge_base_id = kb.id "
                        + "GROUP BY kb.id, kb.course_id, kb.name, kb.description, kb.created_at "
                        + "ORDER BY kb.id",
                (rs, rowNum) -> new KnowledgeBaseResponse(
                        rs.getLong("id"),
                        rs.getLong("course_id"),
                        rs.getString("name"),
                        rs.getString("description"),
                        rs.getInt("document_count"),
                        rs.getTimestamp("created_at").toLocalDateTime()));
    }

    public KnowledgeBaseResponse createKnowledgeBase(KnowledgeBaseRequest request) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement ps = connection.prepareStatement(
                    "INSERT INTO knowledge_bases (course_id, name, description) VALUES (?, ?, ?)",
                    Statement.RETURN_GENERATED_KEYS);
            ps.setLong(1, request.courseId());
            ps.setString(2, request.name());
            ps.setString(3, request.description());
            return ps;
        }, keyHolder);
        Number key = keyHolder.getKey();
        Long id = key == null ? null : key.longValue();
        return new KnowledgeBaseResponse(id, request.courseId(), request.name(), request.description(), 0, null);
    }

    public void deleteKnowledgeBase(Long id) {
        jdbcTemplate.update("DELETE FROM documents WHERE knowledge_base_id = ?", id);
        jdbcTemplate.update("DELETE FROM knowledge_bases WHERE id = ?", id);
    }

    public List<DocumentResponse> listDocuments(Long knowledgeBaseId) {
        return jdbcTemplate.query(
                "SELECT id, knowledge_base_id, source_name, file_name, page_count, created_at "
                        + "FROM documents WHERE knowledge_base_id = ? ORDER BY id",
                (rs, rowNum) -> new DocumentResponse(
                        rs.getLong("id"),
                        rs.getLong("knowledge_base_id"),
                        rs.getString("source_name"),
                        rs.getString("file_name"),
                        rs.getObject("page_count", Integer.class),
                        "ready",
                        rs.getTimestamp("created_at").toLocalDateTime()),
                knowledgeBaseId);
    }

    public Long insertDocument(Long knowledgeBaseId, String sourceName, String fileName, Integer pageCount) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement ps = connection.prepareStatement(
                    "INSERT INTO documents (knowledge_base_id, source_name, file_name, page_count) "
                            + "VALUES (?, ?, ?, ?)",
                    Statement.RETURN_GENERATED_KEYS);
            ps.setLong(1, knowledgeBaseId);
            ps.setString(2, sourceName);
            ps.setString(3, fileName);
            ps.setObject(4, pageCount);
            return ps;
        }, keyHolder);
        Number key = keyHolder.getKey();
        return key == null ? null : key.longValue();
    }
}
