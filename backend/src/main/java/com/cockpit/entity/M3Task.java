package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m3_task")
public class M3Task {
    @TableId
    private String id;
    private String name;
    private String avatar;
    private String phase;
    private Integer progress;
    private Integer violations;
    private String color;
}
