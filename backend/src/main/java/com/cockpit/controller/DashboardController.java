package com.cockpit.controller;

import com.cockpit.common.R;
import com.cockpit.entity.SysMetric;
import com.cockpit.mapper.SysMetricMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api")
public class DashboardController {
    @Autowired
    private SysMetricMapper sysMetricMapper;

    @GetMapping("/dashboard")
    public R<List<SysMetric>> dashboard() {
        return R.ok(sysMetricMapper.selectList(null));
    }
}
