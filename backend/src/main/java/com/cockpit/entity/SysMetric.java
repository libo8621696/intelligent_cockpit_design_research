package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("sys_metrics")
public class SysMetric {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String label;
    private String value;
    private String color;
    private String icon;
}
