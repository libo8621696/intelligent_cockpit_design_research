package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m3_constraint_model")
public class M3ConstraintModel {
    @TableId
    private String id;
    private String name;
    private String version;
    private Integer rules;
    private String status;
    private Integer coverage;
}
