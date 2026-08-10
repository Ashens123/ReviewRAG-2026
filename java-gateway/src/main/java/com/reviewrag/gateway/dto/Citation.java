package com.reviewrag.gateway.dto;

import java.util.List;

/**
 * 回答引用的资料片段（含溯源元数据，供前端高亮）。
 */
public record Citation(
        String text,
        Integer pageNumber,
        String section,
        String blockType,
        List<Double> boundingBox,
        Double distance,
        String source,
        Double pageWidth,
        Double pageHeight,
        String pageImageUrl) {
}
