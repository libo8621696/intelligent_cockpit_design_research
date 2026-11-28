package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m1_scenario")
public class M1Scenario {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String category;
    private String code;
    private String subScenario;
    private String scenarioDesc;
    private String scenarioElements;
    private String flightPhase;
    private String flightEnv;
    private String aircraftStatus;
    private String crewInvolved;
    private String relatedParticipants;
    private String aircraftSystems;
    private String interactionActivities;
    private String interactionConstraints;
    private String interactionCommands;
    private Double cmdResponseTime;
    private Integer cmdAccuracy;
    private Double touchResponseTime;
    private Integer touchAccuracy;
    private Double perceptionResponseTime;
    private Integer perceptionAccuracy;
}
