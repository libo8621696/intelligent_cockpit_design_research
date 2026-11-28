package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m1_command_mapping")
public class M1CommandMapping {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String commandId;
    private String interactionCommand;
    private String flightPhase;
    private String voiceRepresentation;
    private String voiceInteractionAction;
    private String voiceInteractionResult;
    private String touchRepresentation;
    private String touchInteractionAction;
    private String touchInteractionResult;
    private String perceptionRepresentation;
    private String perceptionInteractionAction;
    private String perceptionInteractionResult;
    private String primaryModal;
    private String fallbackModal;
    private String applicableCondition;
}
