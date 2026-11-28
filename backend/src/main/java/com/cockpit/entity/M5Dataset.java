package com.cockpit.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("m5_dataset")
public class M5Dataset {
    @TableId(type = IdType.AUTO)
    private Integer id;
    private String name;
    private Integer samples;
    private Integer classes;
    private String source;
    private String status;
}
