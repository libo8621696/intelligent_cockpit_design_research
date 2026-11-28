package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m4_asr_model")
public class M4AsrModel {
    @TableId
    private String id;
    private String name;
    private String type;
    private String params;
    private String lang;
    private Integer finetuned;
    private Double wer;
    private Integer latency;
}
