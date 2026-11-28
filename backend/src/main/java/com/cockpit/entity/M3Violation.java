package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m3_violation")
public class M3Violation {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String violationTime;
    private String ruleId;
    private String description;
    private String severity;
    private String taskId;
}
