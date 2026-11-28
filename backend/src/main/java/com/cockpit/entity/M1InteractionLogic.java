package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m1_interaction_logic")
public class M1InteractionLogic {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private Integer scenarioId;
    private String flightPhase;
    private String voiceLogic;
    private String touchLogic;
    private String perceptionLogic;
    private String unifiedCommand;
    private String logicStatus;
    private String humanMachineRole;
}
