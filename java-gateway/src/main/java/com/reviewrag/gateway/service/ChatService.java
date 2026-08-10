package com.reviewrag.gateway.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.reviewrag.gateway.dto.ChatRequest;
import com.reviewrag.gateway.dto.ChatResponse;
import org.springframework.stereotype.Service;

/**
 * 问答编排：调用当前 RAG 策略生成回答，并按需将会话消息落库。
 */
@Service
public class ChatService {

    private final RagStrategy ragStrategy;
    private final ChatHistoryService chatHistoryService;
    private final ObjectMapper objectMapper;

    public ChatService(
            RagStrategy ragStrategy,
            ChatHistoryService chatHistoryService,
            ObjectMapper objectMapper) {
        this.ragStrategy = ragStrategy;
        this.chatHistoryService = chatHistoryService;
        this.objectMapper = objectMapper;
    }

    public ChatResponse chat(ChatRequest request) throws Exception {
        ChatResponse response = ragStrategy.chat(
                request.question(), request.topKOrDefault(), request.knowledgeBaseId());
        Long sessionId = request.sessionId();
        if (sessionId != null) {
            try {
                chatHistoryService.saveMessage(sessionId, "user", request.question(), null);
                chatHistoryService.saveMessage(
                        sessionId,
                        "assistant",
                        response.answer(),
                        objectMapper.writeValueAsString(response.citations()));
            } catch (Exception ignored) {
                // 历史落库失败不影响问答主流程
            }
        }
        return response;
    }
}
