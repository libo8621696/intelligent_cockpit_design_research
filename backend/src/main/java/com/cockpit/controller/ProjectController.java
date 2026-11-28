package com.cockpit.controller;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.cockpit.common.R;
import com.cockpit.entity.Project;
import com.cockpit.mapper.ProjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/projects")
public class ProjectController {
    @Autowired
    private ProjectMapper projectMapper;

    @GetMapping
    public R<List<Project>> list() {
        return R.ok(projectMapper.selectList(
            new LambdaQueryWrapper<Project>().orderByAsc(Project::getId)));
    }

    @GetMapping("/{id}")
    public R<Project> getById(@PathVariable String id) {
        return R.ok(projectMapper.selectById(id));
    }

    @PutMapping("/{id}")
    public R<Void> update(@PathVariable String id, @RequestBody Project project) {
        project.setId(id);
        projectMapper.updateById(project);
        return R.ok(null);
    }

    @PostMapping
    public R<Project> create(@RequestBody Project project) {
        projectMapper.insert(project);
        return R.ok(project);
    }

    @DeleteMapping("/{id}")
    public R<Void> delete(@PathVariable String id) {
        projectMapper.deleteById(id);
        return R.ok(null);
    }
}
