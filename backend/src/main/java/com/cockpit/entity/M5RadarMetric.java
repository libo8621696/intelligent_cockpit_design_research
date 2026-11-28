package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m5_radar_metric")
public class M5RadarMetric {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String metric;
    private Integer mA;
    private Integer mB;
    private Integer mC;
    private Integer mD;
    private Integer mH;
}
