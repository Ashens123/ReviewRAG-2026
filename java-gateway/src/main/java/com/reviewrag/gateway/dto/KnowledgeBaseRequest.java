package com.reviewrag.gateway.dto;

/**
 * 创建知识库请求。
 */
public record KnowledgeBaseRequest(Long courseId, String name, String description) {
}
