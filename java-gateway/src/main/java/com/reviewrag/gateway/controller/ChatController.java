package com.reviewrag.gateway.controller;

import com.reviewrag.gateway.dto.ChatRequest;
import com.reviewrag.gateway.dto.ChatResponse;
import com.reviewrag.gateway.dto.ChatSessionRequest;
import com.reviewrag.gateway.dto.MessageResponse;
import com.reviewrag.gateway.service.ChatService;
import com.reviewrag.gateway.service.ChatHistoryService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

/**
 * RAG 问答接口：POST /api/chat。
 */
@RestController
@RequestMapping("/api")
public class ChatController {

    private final ChatService chatService;
    private final ChatHistoryService chatHistoryService;

    public ChatController(ChatService chatService, ChatHistoryService chatHistoryService) {
        this.chatService = chatService;
        this.chatHistoryService = chatHistoryService;
    }

    @PostMapping("/chat")
    public ResponseEntity<?> chat(@RequestBody ChatRequest request) {
        try {
            ChatResponse response = chatService.chat(request);
            return ResponseEntity.ok(response);
        } catch (Exception ex) {
            String message = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            return ResponseEntity.status(502).body(Map.of("error", message));
        }
    }

    @PostMapping("/sessions")
    public ResponseEntity<?> createSession(@RequestBody ChatSessionRequest request) {
        try {
            return ResponseEntity.ok(chatHistoryService.createSession(
                    request.userId(), request.knowledgeBaseId(), request.title()));
        } catch (Exception ex) {
            String message = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            return ResponseEntity.status(502).body(Map.of("error", message));
        }
    }

    @GetMapping("/sessions/{id}/messages")
    public ResponseEntity<?> messages(@PathVariable Long id) {
        try {
            List<MessageResponse> messages = chatHistoryService.listMessages(id);
            return ResponseEntity.ok(messages);
        } catch (Exception ex) {
            String message = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            return ResponseEntity.status(502).body(Map.of("error", message));
        }
    }
}
