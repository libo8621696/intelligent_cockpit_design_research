package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m4_noise")
public class M4Noise {
    @TableId
    private String id;
    private String name;
    private Integer snr;
    private String freqRange;
    private Integer samples;
    private String category;
    private String level;
}
