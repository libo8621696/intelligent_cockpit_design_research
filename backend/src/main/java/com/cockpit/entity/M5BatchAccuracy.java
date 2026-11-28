package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m5_batch_accuracy")
public class M5BatchAccuracy {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String batchName;
    private Double resnet;
    private Double vit;
    private Double yolo;
    private Double tinyAlert;
}
