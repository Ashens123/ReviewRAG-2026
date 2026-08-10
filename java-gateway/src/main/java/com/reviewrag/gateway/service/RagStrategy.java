package com.reviewrag.gateway.service;

import com.reviewrag.gateway.dto.ChatResponse;

/**
 * RAG 问答策略接口。
 *
 * <p>当前默认实现为无 Agent 的确定性策略（{@link NonAgentRagStrategy}）；
 * 后续 Agent 化（意图路由、多步工具调用）时实现同一接口即可替换。</p>
 */
public interface RagStrategy {

    ChatResponse chat(String question, int topK, Long knowledgeBaseId) throws Exception;
}
