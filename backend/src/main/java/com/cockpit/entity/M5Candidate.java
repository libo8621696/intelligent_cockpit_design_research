package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m5_candidate")
public class M5Candidate {
    @TableId
    private String id;
    private String name;
    private String type;
    private String task;
    private Double accuracy;
    private Integer latency;
    private Double power;
    private String sizeMb;
    private String status;
    private String color;
    private Double precisionVal;
    private Double recallVal;
    private Double f1;
}
