package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("scene_scoring_source")
public class SceneScoringSource {
    @TableId(type = IdType.INPUT)
    private String projectId;
    private String fileName;
    private String rowsJson;
    private String criteriaJson;
    private String updatedAt;
}
