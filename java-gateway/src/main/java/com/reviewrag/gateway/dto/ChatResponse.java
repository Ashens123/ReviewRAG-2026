package com.reviewrag.gateway.dto;

import java.util.List;

/**
 * 问答响应：生成的答案与引用列表。
 */
public record ChatResponse(String answer, List<Citation> citations) {
}
