package com.reviewrag.gateway.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.reviewrag.gateway.dto.ChatResponse;
import com.reviewrag.gateway.dto.Citation;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.tool.ToolCallback;
import org.springframework.ai.tool.ToolCallbackProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 无 Agent 的确定性 RAG 策略：MCP 检索 → 提示词组装 → 模型生成。
 */
@Service
public class NonAgentRagStrategy implements RagStrategy {

    private static final int MAX_CITATIONS = 5;

    private static final String SYSTEM_PROMPT = """
            你是校园复习智能辅导系统的答疑助手。请严格遵守以下规则：
            1. 只能依据用户提供的参考资料回答，不得使用资料之外的知识；
            2. 若参考资料不足以回答，请明确说明"资料不足"，不要编造；
            3. 引用资料时用 [n] 标注，n 对应资料编号；
            4. 使用中文回答，简洁清晰，可适当给出学习建议；
            5. 请综合所有提供的引用片段组织回答，不要只依赖第一条；
            6. 若资料只覆盖部分章节/内容，请明确说明已覆盖的页码范围，
               并提示该主题的详细内容可能分布在知识库的其他章节；
               严禁编造资料之外的任何内容。
            """;

    private final ChatClient chatClient;
    private final ToolCallbackProvider toolCallbackProvider;
    private final ObjectMapper objectMapper;
    private final String pythonBaseUrl;

    public NonAgentRagStrategy(
            ChatClient.Builder builder,
            ToolCallbackProvider toolCallbackProvider,
            ObjectMapper objectMapper,
            @Value("${reviewrag.python-base-url:http://localhost:8000}") String pythonBaseUrl) {
        this.chatClient = builder.build();
        this.toolCallbackProvider = toolCallbackProvider;
        this.objectMapper = objectMapper;
        this.pythonBaseUrl = pythonBaseUrl;
    }

    @Override
    public ChatResponse chat(String question, int topK, Long knowledgeBaseId) throws Exception {
        ToolCallback searchTool = findSearchTool();
        if (searchTool == null) {
            throw new IllegalStateException(
                    "MCP 工具 search_documents 未注册，请确认 Python MCP Server 已启动。");
        }

        // 查询改写：把问题扩展为多个子查询，多路召回后合并，缓解字面匹配局限
        List<String> subQueries = expandQueries(question);
        List<Citation> allCitations = new ArrayList<>();
        int perQuery = Math.max(8, topK * 2);
        for (String subQuery : subQueries) {
            String toolInput = objectMapper.writeValueAsString(Map.of(
                    "query", subQuery,
                    "top_k", perQuery,
                    "knowledge_base_id", knowledgeBaseId == null ? 0 : knowledgeBaseId));
            String toolResult = searchTool.call(toolInput);
            JsonNode root = unwrapToolResult(toolResult);
            if (!"ok".equals(root.path("status").asText())) {
                continue; // 单个子查询失败不影响整体
            }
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
                String source = item.path("source").asText();
                // 页面尺寸来自入库元数据；老数据缺失时退回区块尺寸
                double pageWidth = item.path("page_width").asDouble();
                double pageHeight = item.path("page_height").asDouble();
                if (pageWidth <= 0 && boundingBox.size() >= 4) {
                    pageWidth = boundingBox.get(2) - boundingBox.get(0);
                    pageHeight = boundingBox.get(3) - boundingBox.get(1);
                }
                String pageImageUrl = pythonBaseUrl + "/api/page-image?file="
                        + URLEncoder.encode(source, StandardCharsets.UTF_8)
                        + "&page=" + page;

                allCitations.add(new Citation(
                        text, page, section, blockType, boundingBox, distance,
                        source, pageWidth, pageHeight, pageImageUrl));
            }
        }

        // 按页去重：每页仅保留相似度最高的一条引用，避免整页重复出现
        List<Citation> citations = dedupeByPage(allCitations, MAX_CITATIONS);
        if (citations.isEmpty()) {
            throw new IllegalStateException("未检索到相关资料，请先入库相关文档后再提问。");
        }

        StringBuilder materials = new StringBuilder();
        int index = 1;
        for (Citation citation : citations) {
            materials.append("[").append(index++).append("] ")
                    .append("(第").append(citation.pageNumber()).append("页");
            String source = citation.source();
            if (!source.isEmpty()) {
                materials.append("，来源：").append(source);
            }
            String section = citation.section();
            if (!section.isEmpty()) {
                materials.append("，章节：").append(section);
            }
            String blockType = citation.blockType();
            if (!blockType.isEmpty()) {
                materials.append("，类型：").append(blockType);
            }
            materials.append(") ").append(citation.text()).append("\n");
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
     * 让 LLM 把复习问题改写成 2~4 个检索子查询，覆盖同义表达与相关概念；
     * 改写失败时回退为原始问题单路检索。
     */
    private List<String> expandQueries(String question) {
        List<String> fallback = List.of(question);
        try {
            String prompt = "请把下面的复习问题改写成 2~4 个更适合向量检索的独立子查询，"
                    + "覆盖同义表达和相关概念，方便召回字面不同但语义相关的内容。\n"
                    + "问题：" + question + "\n"
                    + "只输出 JSON 字符串数组，例如 [\"查询一\", \"查询二\"]，不要输出其他内容。";
            String content = chatClient.prompt()
                    .system("你是检索查询扩展器，只负责输出 JSON 数组。")
                    .user(prompt)
                    .call()
                    .content();
            String cleaned = content == null ? "" : content.replace("```json", "").replace("```", "").trim();
            int start = cleaned.indexOf('[');
            int end = cleaned.lastIndexOf(']');
            JsonNode array = start >= 0 && end > start
                    ? objectMapper.readTree(cleaned.substring(start, end + 1))
                    : null;
            if (array == null || !array.isArray()) {
                return fallback;
            }
            List<String> queries = new ArrayList<>();
            queries.add(question);
            for (JsonNode node : array) {
                String query = node.asText().trim();
                if (!query.isEmpty() && !queries.contains(query) && queries.size() < 5) {
                    queries.add(query);
                }
            }
            return queries.size() > 1 ? queries : fallback;
        } catch (Exception ignored) {
            return fallback;
        }
    }

    private List<Citation> dedupeByPage(List<Citation> citations, int max) {
        Map<Integer, Citation> bestByPage = new LinkedHashMap<>();
        for (Citation citation : citations) {
            Citation previous = bestByPage.get(citation.pageNumber());
            if (previous == null || citation.distance() > previous.distance()) {
                bestByPage.put(citation.pageNumber(), citation);
            }
        }
        List<Citation> result = new ArrayList<>(bestByPage.values());
        if (result.size() > max) {
            result = new ArrayList<>(result.subList(0, max));
        }
        return result;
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
