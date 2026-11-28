package com.cockpit.controller;

import com.cockpit.common.R;
import com.cockpit.entity.M3ConstraintModel;
import com.cockpit.entity.M3Task;
import com.cockpit.entity.M3Violation;
import com.cockpit.mapper.M3ConstraintModelMapper;
import com.cockpit.mapper.M3TaskMapper;
import com.cockpit.mapper.M3ViolationMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/module3")
public class Module3Controller {
    @Autowired
    private M3ConstraintModelMapper constraintModelMapper;
    @Autowired
    private M3TaskMapper taskMapper;
    @Autowired
    private M3ViolationMapper violationMapper;

    @GetMapping("/constraint-models")
    public R<List<M3ConstraintModel>> models() {
        return R.ok(constraintModelMapper.selectList(null));
    }

    @GetMapping("/tasks")
    public R<List<M3Task>> tasks() {
        return R.ok(taskMapper.selectList(null));
    }

    @GetMapping("/violations")
    public R<List<M3Violation>> violations() {
        return R.ok(violationMapper.selectList(null));
    }

    @GetMapping("/report")
    public R<String> report() {
        return R.ok("覆盖6个飞行阶段，执行5类数字人任务，加载3个约束模型（96条规则），总仿真时长4.2小时。");
    }
}
