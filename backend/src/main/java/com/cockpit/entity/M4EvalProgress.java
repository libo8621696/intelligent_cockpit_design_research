package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m4_eval_progress")
public class M4EvalProgress {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String batchName;
    private Integer processed;
    private Double wer;
    private Double cer;
    private Double rtf;
}
