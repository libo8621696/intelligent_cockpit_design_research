package com.cockpit.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.cockpit.entity.M1Scenario;
import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface M1ScenarioMapper extends BaseMapper<M1Scenario> {

    /**
     * Batch insert scenarios using a single INSERT with multiple VALUES clauses.
     * Uses MyBatis &lt;foreach&gt; to generate efficient batch SQL for SQLite.
     *
     * SQLite parameter limit is 999; each row has ~20 params → max ~49 rows per batch.
     * Caller should split large lists into batches of 40-50 rows.
     */
    @Insert("<script>" +
        "INSERT INTO m1_scenario (category, code, sub_scenario, scenario_desc, scenario_elements, " +
        "flight_phase, flight_env, aircraft_status, crew_involved, related_participants, " +
        "aircraft_systems, interaction_activities, interaction_constraints, interaction_commands, " +
        "cmd_response_time, cmd_accuracy, touch_response_time, touch_accuracy, " +
        "perception_response_time, perception_accuracy) VALUES " +
        "<foreach collection='list' item='item' separator=','>" +
        "(#{item.category}, #{item.code}, #{item.subScenario}, #{item.scenarioDesc}, #{item.scenarioElements}, " +
        "#{item.flightPhase}, #{item.flightEnv}, #{item.aircraftStatus}, #{item.crewInvolved}, #{item.relatedParticipants}, " +
        "#{item.aircraftSystems}, #{item.interactionActivities}, #{item.interactionConstraints}, #{item.interactionCommands}, " +
        "#{item.cmdResponseTime}, #{item.cmdAccuracy}, #{item.touchResponseTime}, #{item.touchAccuracy}, " +
        "#{item.perceptionResponseTime}, #{item.perceptionAccuracy})" +
        "</foreach>" +
        "</script>")
    int insertBatch(@Param("list") List<M1Scenario> list);
}
