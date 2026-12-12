# B.HINT

## 说明

块提示信息(*Block Hint*)<br>
本指令可用于**一体块或分离块**的块头中对硬件执行过程传递的一些**提示信息**。

## 汇编语法

### 块信息提示

```asm
    B.HINT {BR.{likely, unlikely}, TEMP.{hot, warm, cool, none}, PRFSIZE}
```

- **BR表示跳转提示**，可选后缀包括：
    - likely代表大概率跳转；
    - unlikely代表大概率顺延。
- **TEMP表示本块指令的热度**，可选后缀包括：
    - hot代表非常热，需要保留在BCache中;
    - warm代表较热；
    - cool代表较冷;
    - none代表无热度信息。
- **PRFSIZE为预取提示**：产生预取，从当前块指令所在cacheline开始预取`PRFSIZE`个cacheline。

### 间接跳转目标提示

```asm
    B.HINT BR.LIKELY <simm16>
```

- 仅用于 `IND` 间接跳转块头，与普通 `B.HINT` 共用每块至多一条的限制。
- `simm16` 为有符号半字偏移，相对块 `BPC`，范围 `[-65536, +65534]` 字节，2 字节对齐。
- `V=0` 或目标不可用时忽略预测；只影响取指/预测，不改变真实间接跳转目标、异常、退休和结果。
- 编码为 mask `0x00007fff` / match `0x00002033`，`simm16` 位于位 `31..16`，`V` 位于位 `15`。

### 程序流起止标记

```asm
    B.HINT TRACE.{begin, end}
```

其中，**TRACE参数**表示程序流的开始或结束标记，包含两个可选后缀：
    
- **begin**：表示程序流的起始位置。
- **end**：表示程序流的结束位置。

需要额外注意的是，`B.HINT TRACE.xx`指令是一条特殊的块起始指令。其作用类似于一条`BSTART`指令，但是会 **开启一个空块**。

## 编码格式

块信息提示指令：

![B.HINT](../../figs/bitfield/svg/BlockHeader_32bit/B.HINT.svg)

- **V**：跳转提示有效位，置1时提示有效，置0时硬件自行预测。
- **L/UL**：跳转提示标志位：0大概率顺延，1代表大概率跳转。
- **Temp**：代表本块指令的热度：
    - 11代表非常热;
    - 10代表较热;
    - 01代表较冷;
    - 00代表无热度信息。
- **Prefetch_size**用于编码PRFSIZE。

程序流起止标记指令：

![B.HINT](../../figs/bitfield/svg/BlockHeader_32bit/B.HINT_1.svg)

B/E为开始或结束标志位：**0表示开始**，**1表示结束**。

## 备注

本指令在同一个块头中不允许重复定义。
