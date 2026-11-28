package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m2_issue")
public class M2Issue {
    @TableId
    private String id;
    private String fileName;
    private Integer lineNo;
    private String type;
    private String description;
    private String severity;
    private String ruleId;
}
