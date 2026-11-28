package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("projects")
public class Project {
    @TableId(type = IdType.INPUT)
    private String id;
    private String name;
    private String aircraftModel;
    private String objective;
    private String description;
    private String phase;
    private String manager;
    private String operator;
    private String createdAt;
}
