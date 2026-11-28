package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("scene_scoring")
public class SceneScoring {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String projectId;
    private String rowNo;
    private Integer visualScore;
    private Integer voiceScore;
    private String briefBasis;
    private String taskType;
    private String leafNode;
    private String evidence;
    private String updatedAt;
}
