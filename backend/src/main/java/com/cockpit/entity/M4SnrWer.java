package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m4_snr_wer")
public class M4SnrWer {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private Integer snr;
    private Double wl;
    private Double aa;
    private Double cc;
    private Double ds;
}
