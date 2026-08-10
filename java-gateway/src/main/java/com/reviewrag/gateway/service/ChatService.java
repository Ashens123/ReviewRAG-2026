package com.reviewrag.gateway.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.reviewrag.gateway.dto.ChatResponse;
import com.reviewrag.gateway.dto.Citation;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.tool.ToolCallback;
import org.springframework.ai.tool.ToolCallbackProvider;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * RAG 问答服务：问题 → MCP 调用 Python search_documents → 组装提示词 → DeepSeek 生成。
 */
@Service
public class ChatService {

    private static final String SYSTEM_PROMPT = """
            你是校园复习智能辅导系统的答疑助手。请严格遵守以下规则：
            1. 只能依据用户提供的参考资料回答，不得使用资料之外的知识；
            2. 若参考资料不足以回答，请明确说明"资料不足"，不要编造；
            3. 引用资料时用 [n] 标注，n 对应资料编号；
            4. 使用中文回答，简洁清晰，可适当给出学习建议。
            """;

    private final ChatClient chatClient;
    private final ToolCallbackProvider toolCallbackProvider;
    private final ObjectMapper objectMapper;

    public ChatService(
            ChatClient.Builder builder,
            ToolCallbackProvider toolCallbackProvider,
            ObjectMapper objectMapper) {
        this.chatClient = builder.build();
        this.toolCallbackProvider = toolCallbackProvider;
        this.objectMapper = objectMapper;
    }

    public ChatResponse chat(String question, int topK) throws Exception {
        ToolCallback searchTool = findSearchTool();
        if (searchTool == null) {
            throw new IllegalStateException(
                    "MCP 工具 search_documents 未注册，请确认 Python MCP Server 已启动。");
        }

        String toolInput = objectMapper.writeValueAsString(Map.of("query", question, "top_k", topK));
        String toolResult = searchTool.call(toolInput);
        JsonNode root = unwrapToolResult(toolResult);
        if (!"ok".equals(root.path("status").asText())) {
            throw new IllegalStateException("search_documents 调用失败: " + toolResult);
        }

        List<Citation> citations = new ArrayList<>();
        StringBuilder materials = new StringBuilder();
        int index = 1;
        for (JsonNode item : root.path("results")) {
            String text = item.path("text_content").asText();
            int page = item.path("page_number").asInt();
            String section = item.path("section").asText();
            String blockType = item.path("block_type").asText();
            List<Double> boundingBox = new ArrayList<>();
            for (JsonNode value : item.path("bounding_box")) {
                boundingBox.add(value.asDouble());
            }
            double distance = item.path("distance").asDouble();

            citations.add(new Citation(text, page, section, blockType, boundingBox, distance));
            materials.append("[").append(index++).append("] ")
                    .append("(第").append(page).append("页");
            if (!section.isEmpty()) {
                materials.append("，章节：").append(section);
            }
            if (!blockType.isEmpty()) {
                materials.append("，类型：").append(blockType);
            }
            materials.append(") ").append(text).append("\n");
        }

        if (citations.isEmpty()) {
            throw new IllegalStateException("未检索到相关资料，请先入库相关文档后再提问。");
        }

        String userPrompt = "参考资料：\n" + materials + "\n问题：" + question;
        String answer = chatClient.prompt()
                .system(SYSTEM_PROMPT)
                .user(userPrompt)
                .call()
                .content();
        return new ChatResponse(answer, citations);
    }

    /**
     * MCP 工具返回值通常是 [{"text": "<JSON 字符串>"}] 结构，
     * 需先取出 text 字段再按 JSON 解析。
     */
    private JsonNode unwrapToolResult(String toolResult) throws Exception {
        JsonNode node = objectMapper.readTree(toolResult);
        if (node.isArray() && node.size() > 0 && node.get(0).has("text")) {
            return objectMapper.readTree(node.get(0).path("text").asText());
        }
        return node;
    }

    private ToolCallback findSearchTool() {
        for (ToolCallback callback : toolCallbackProvider.getToolCallbacks()) {
            if (callback.getToolDefinition().name().endsWith("search_documents")) {
                return callback;
            }
        }
        return null;
    }
}
