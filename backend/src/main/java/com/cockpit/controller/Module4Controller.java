package com.cockpit.controller;

import com.cockpit.common.R;
import com.cockpit.entity.M4Noise;
import com.cockpit.entity.M4AsrModel;
import com.cockpit.entity.M4SnrWer;
import com.cockpit.entity.M4EvalProgress;
import com.cockpit.mapper.M4NoiseMapper;
import com.cockpit.mapper.M4AsrModelMapper;
import com.cockpit.mapper.M4SnrWerMapper;
import com.cockpit.mapper.M4EvalProgressMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/module4")
public class Module4Controller {
    @Autowired
    private M4NoiseMapper noiseMapper;
    @Autowired
    private M4AsrModelMapper asrModelMapper;
    @Autowired
    private M4SnrWerMapper snrWerMapper;
    @Autowired
    private M4EvalProgressMapper evalProgressMapper;

    @GetMapping("/noises")
    public R<List<M4Noise>> noises() {
        return R.ok(noiseMapper.selectList(null));
    }

    @GetMapping("/asr-models")
    public R<List<M4AsrModel>> asrModels() {
        return R.ok(asrModelMapper.selectList(null));
    }

    @GetMapping("/snr-wer")
    public R<List<M4SnrWer>> snrWer() {
        return R.ok(snrWerMapper.selectList(null));
    }

    @GetMapping("/eval-progress")
    public R<List<M4EvalProgress>> evalProgress() {
        return R.ok(evalProgressMapper.selectList(null));
    }
}
