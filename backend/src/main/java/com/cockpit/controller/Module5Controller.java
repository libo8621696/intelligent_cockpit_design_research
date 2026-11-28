package com.cockpit.controller;

import com.cockpit.common.R;
import com.cockpit.entity.M5Candidate;
import com.cockpit.entity.M5Dataset;
import com.cockpit.entity.M5RadarMetric;
import com.cockpit.entity.M5BatchAccuracy;
import com.cockpit.mapper.M5CandidateMapper;
import com.cockpit.mapper.M5DatasetMapper;
import com.cockpit.mapper.M5RadarMetricMapper;
import com.cockpit.mapper.M5BatchAccuracyMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/module5")
public class Module5Controller {
    @Autowired
    private M5CandidateMapper candidateMapper;
    @Autowired
    private M5DatasetMapper datasetMapper;
    @Autowired
    private M5RadarMetricMapper radarMetricMapper;
    @Autowired
    private M5BatchAccuracyMapper batchAccuracyMapper;

    @GetMapping("/candidates")
    public R<List<M5Candidate>> candidates() {
        return R.ok(candidateMapper.selectList(null));
    }

    @GetMapping("/datasets")
    public R<List<M5Dataset>> datasets() {
        return R.ok(datasetMapper.selectList(null));
    }

    @GetMapping("/radar")
    public R<List<M5RadarMetric>> radar() {
        return R.ok(radarMetricMapper.selectList(null));
    }

    @GetMapping("/batch-accuracy")
    public R<List<M5BatchAccuracy>> batchAccuracy() {
        return R.ok(batchAccuracyMapper.selectList(null));
    }
}
