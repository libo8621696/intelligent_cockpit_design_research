package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m1_timeline")
public class M1Timeline {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private Integer scenarioId;
    private Double timeOffset;
    private String modality;
    private Integer eventCount;
    private String eventType;
    private String description;
}
