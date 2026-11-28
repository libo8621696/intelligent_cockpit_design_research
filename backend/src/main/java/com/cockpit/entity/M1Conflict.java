package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m1_conflict")
public class M1Conflict {
    @TableId
    private String id;
    private String conflictType;
    private String severity;
    private String severityReason;
    private String modalA;
    private String modalB;
    private String description;
    private String occurrenceTime;
    private String flightPhase;
    private Integer reactionTimeMs;
    private String status;
}
