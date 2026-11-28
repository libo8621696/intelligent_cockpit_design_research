package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m2_event")
public class M2Event {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String eventTime;
    private String type;
    private String description;
    private String severity;
    private String color;
}
