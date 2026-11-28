package com.cockpit.controller;

import com.cockpit.common.R;
import com.cockpit.entity.M2Issue;
import com.cockpit.entity.M2Event;
import com.cockpit.mapper.M2IssueMapper;
import com.cockpit.mapper.M2EventMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/module2")
public class Module2Controller {
    @Autowired
    private M2IssueMapper issueMapper;
    @Autowired
    private M2EventMapper eventMapper;

    @GetMapping("/issues")
    public R<List<M2Issue>> issues() {
        return R.ok(issueMapper.selectList(null));
    }

    @GetMapping("/events")
    public R<List<M2Event>> events() {
        return R.ok(eventMapper.selectList(null));
    }

    @GetMapping("/stats")
    public R<Map<String, Integer>> stats() {
        Map<String, Integer> map = new HashMap<>();
        map.put("files", 6);
        map.put("rules", 86);
        map.put("issues", 6);
        map.put("fixed", 0);
        return R.ok(map);
    }
}
